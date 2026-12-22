from typing import Any

import chess

from reassess.models import (
    GameAnalysis,
    ImbalanceNote,
    MoveClass,
    PlyAnalysis,
)
from reassess.stockfish import MATE_SCORE, cp_to_win_percent

CLASSIFICATION_LABELS: dict[MoveClass, str] = {
    MoveClass.GREAT: "Great move",
    MoveClass.GOOD: "Good move",
    MoveClass.FORCED: "Forced move",
    MoveClass.INACCURACY: "Inaccuracy",
    MoveClass.MISTAKE: "Mistake",
    MoveClass.BLUNDER: "Blunder",
}

NOTE_LABELS: dict[str, str] = {
    "material_gain": "Выигрыш материала",
    "material_loss": "Потеря материала",
    "equal_trade": "Равный размен",
    "bishop_pair_gained": "Получена пара слонов",
    "bishop_pair_lost": "Потеряна пара слонов",
    "good_bishop": "Хороший слон",
    "bad_bishop": "Плохой слон",
    "active_bishop": "Активный слон",
    "knight_outpost": "Форпост для коня",
    "minor_piece_trade": "Размен лёгких фигур",
}


def format_clock(seconds: float | None) -> str | None:
    """Format remaining clock seconds as H:MM:SS or M:SS."""
    if seconds is None or seconds < 0:
        return None
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_eval(eval_cp: int | None) -> str:
    """Format centipawn or mate score from White's perspective."""
    if eval_cp is None:
        return "0.0"
    if abs(eval_cp) >= MATE_SCORE - 500:
        plies_to_mate = max(1, MATE_SCORE - abs(eval_cp))
        return f"#{plies_to_mate}"
    pawns = eval_cp / 100.0
    if pawns > 0:
        return f"+{pawns:.1f}"
    return f"{pawns:.1f}"


def uci_move_to_san(fen: str, uci: str | None) -> str | None:
    """Convert a single UCI move from a FEN position to SAN notation."""
    if not uci:
        return None
    board = chess.Board(fen)
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return None
    if move not in board.legal_moves:
        return None
    return board.san(move)


def uci_pv_to_san(fen: str, pv_uci: tuple[str, ...], limit: int = 6) -> list[str]:
    """Convert a sequence of UCI moves from a FEN position to SAN notation."""
    if not pv_uci:
        return []
    board = chess.Board(fen)
    moves_san: list[str] = []
    for uci in pv_uci[:limit]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in board.legal_moves:
            break
        moves_san.append(board.san(move))
        board.push(move)
    return moves_san


def format_imbalance_note(note: ImbalanceNote, is_refutation: bool = False) -> str:
    """Format an ImbalanceNote into a human-readable string."""
    raw_code = note.code.removeprefix("allows_") if is_refutation else note.code
    label = NOTE_LABELS.get(raw_code, raw_code.replace("_", " "))
    prefix = "Допускает: " if is_refutation else ""
    if note.details:
        detail_parts = [f"{k}={v}" for k, v in note.details.items()]
        return f"{prefix}{label} ({', '.join(detail_parts)})"
    return f"{prefix}{label}"


def build_ply_summary(pa: PlyAnalysis, best_move_san: str | None) -> list[str]:
    """Build human-readable summary lines for a ply in Python."""
    lines: list[str] = []
    label = CLASSIFICATION_LABELS.get(pa.classification, str(pa.classification))

    if (
        pa.classification in {MoveClass.INACCURACY, MoveClass.MISTAKE, MoveClass.BLUNDER}
        and best_move_san
    ):
        lines.append(f"{label}. {best_move_san} was best.")
    else:
        lines.append(label)

    if pa.comment:
        lines.append(pa.comment)

    return lines


def serialize_game_analysis(analysis: GameAnalysis) -> dict[str, Any]:
    """Serialize GameAnalysis into a JSON-ready dictionary for the web frontend."""
    headers = analysis.mainline.headers
    plies_by_num = {p.number: p for p in analysis.mainline.plies}

    serialized_plies: list[dict[str, Any]] = []
    for pa in analysis.ply_analyses:
        ply = plies_by_num[pa.ply_number]
        eval_after = pa.engine.eval_after if pa.engine is not None else None
        win_percent = round(cp_to_win_percent(eval_after), 1) if eval_after is not None else 50.0
        best_pv_san = (
            uci_pv_to_san(ply.fen_after, pa.engine.best_pv) if pa.engine is not None else []
        )
        best_move_san = (
            uci_move_to_san(ply.fen_before, pa.engine.best_move) if pa.engine is not None else None
        )

        serialized_plies.append(
            {
                "ply_number": pa.ply_number,
                "move_number": (pa.ply_number + 1) // 2,
                "is_white": ply.is_white,
                "san": ply.san,
                "uci": ply.uci,
                "piece": ply.piece,
                "fen_before": ply.fen_before,
                "fen_after": ply.fen_after,
                "clock_text": format_clock(ply.clock),
                "eval_after": eval_after,
                "eval_text": format_eval(eval_after),
                "win_percent": win_percent,
                "cp_loss": pa.engine.cp_loss if pa.engine is not None else 0,
                "win_loss": pa.engine.win_loss if pa.engine is not None else 0.0,
                "practical_loss": pa.practical_loss,
                "classification": str(pa.classification),
                "classification_label": CLASSIFICATION_LABELS.get(
                    pa.classification, str(pa.classification)
                ),
                "best_move": best_move_san,
                "best_pv": best_pv_san,
                "best_pv_uci": list(pa.engine.best_pv[:6]) if pa.engine is not None else [],
                "refutation_prob": pa.human.refutation_prob if pa.human is not None else None,
                "notes": [
                    {
                        "category": str(n.category),
                        "code": n.code,
                        "impact": str(n.impact),
                        "text": format_imbalance_note(n, is_refutation=False),
                    }
                    for n in (pa.imbalances.notes if pa.imbalances is not None else ())
                ],
                "refutation_notes": [
                    {
                        "category": str(n.category),
                        "code": n.code,
                        "impact": str(n.impact),
                        "text": format_imbalance_note(n, is_refutation=True),
                    }
                    for n in (pa.imbalances.refutation_notes if pa.imbalances is not None else ())
                ],
                "comment": pa.comment,
                "summary_lines": build_ply_summary(pa, best_move_san),
            }
        )

    initial_fen = (
        analysis.mainline.plies[0].fen_before if analysis.mainline.plies else chess.STARTING_FEN
    )

    return {
        "headers": {
            "white": headers.white or "White",
            "black": headers.black or "Black",
            "white_elo": headers.white_elo,
            "black_elo": headers.black_elo,
            "result": headers.result or "*",
            "event": headers.event,
            "date": headers.date,
            "eco": headers.eco,
        },
        "initial_fen": initial_fen,
        "white_accuracy": analysis.white_accuracy,
        "black_accuracy": analysis.black_accuracy,
        "plies": serialized_plies,
    }
