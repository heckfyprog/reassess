from typing import Any

import chess

from reassess.engines.stockfish import MATE_SCORE, cp_to_win_percent
from reassess.pipeline import GameAnalysis
from reassess.strategy.models import ImbalanceNote
from reassess.tactics.models import TacticalNote

SCHEMA_VERSION = "1.0"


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
        dist = max(1, MATE_SCORE - abs(eval_cp))
        return f"#{dist}" if eval_cp > 0 else f"-#{dist}"
    pawns = eval_cp / 100.0
    if abs(pawns) < 0.05:
        return "0.0"
    return f"{pawns:+.1f}"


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


def _serialize_note(note: ImbalanceNote | TacticalNote) -> dict[str, Any]:
    return {
        "category": str(note.category),
        "code": note.code,
        "impact": str(note.impact),
        "details": dict(note.details) if note.details else {},
    }


def serialize_game_analysis(analysis: GameAnalysis) -> dict[str, Any]:
    """Serialize GameAnalysis into a JSON-ready dictionary for external consumers."""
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

        strategy_notes = [_serialize_note(n) for n in (pa.strategy.notes if pa.strategy else ())]
        tactical_notes = [_serialize_note(n) for n in (pa.tactics.notes if pa.tactics else ())]
        refutation_notes = [
            _serialize_note(n) for n in (pa.tactics.refutation_notes if pa.tactics else ())
        ]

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
                "second_eval_before": pa.engine.second_eval_before
                if pa.engine is not None
                else None,
                "pv_gap_win": pa.engine.pv_gap_win if pa.engine is not None else None,
                "is_sharp": pa.engine.is_sharp if pa.engine is not None else False,
                "practical_loss": pa.practical_loss,
                "classification": str(pa.classification),
                "badges": [str(b) for b in pa.badges],
                "best_move": best_move_san,
                "best_move_uci": pa.engine.best_move if pa.engine is not None else None,
                "best_pv": best_pv_san,
                "best_pv_uci": list(pa.engine.best_pv[:6]) if pa.engine is not None else [],
                "refutation_prob": pa.human.refutation_prob if pa.human is not None else None,
                "played_move_prob": pa.human.played_move_prob if pa.human is not None else None,
                "notes": [*tactical_notes, *strategy_notes],
                "refutation_notes": refutation_notes,
                "comment": pa.comment,
            }
        )

    initial_fen = (
        analysis.mainline.plies[0].fen_before if analysis.mainline.plies else chess.STARTING_FEN
    )

    return {
        "schema_version": SCHEMA_VERSION,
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
