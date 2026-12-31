import chess

from reassess.games import Ply
from reassess.tactics.material import analyze_material
from reassess.tactics.models import TacticalImpact, TacticalNote
from reassess.tactics.motifs import analyze_motifs

_MIRRORED_MATERIAL_CODES: dict[str, str] = {
    "material_gain": "material_lost",
    "material_lost": "material_gain",
    "exchange_won": "exchange_lost",
    "exchange_lost": "exchange_won",
    "unequal_trade_won": "unequal_trade_lost",
    "unequal_trade_lost": "unequal_trade_won",
}


def _flip_impact(impact: TacticalImpact) -> TacticalImpact:
    if impact == TacticalImpact.POSITIVE:
        return TacticalImpact.NEGATIVE
    if impact == TacticalImpact.NEGATIVE:
        return TacticalImpact.POSITIVE
    return TacticalImpact.NEUTRAL


def _invert_material_perspective(note: TacticalNote) -> TacticalNote:
    details = dict(note.details) if note.details is not None else None
    if details is not None:
        delta = details.get("delta")
        if isinstance(delta, int) and not isinstance(delta, bool):
            details["delta"] = -delta
    return TacticalNote(
        category=note.category,
        code=_MIRRORED_MATERIAL_CODES.get(note.code, note.code),
        impact=_flip_impact(note.impact),
        details=details,
    )


def detect_refutation_notes(
    ply: Ply,
    best_pv: tuple[str, ...],
) -> tuple[TacticalNote, ...]:
    if not best_pv:
        return ()

    board_before_ply = chess.Board(ply.fen_before)
    played_move = chess.Move.from_uci(ply.uci)
    was_capture = board_before_ply.is_capture(played_move)

    board_after_ply = chess.Board(ply.fen_after)
    first_reply = chess.Move.from_uci(best_pv[0])
    if first_reply not in board_after_ply.legal_moves:
        return ()

    is_recapture = was_capture and first_reply.to_square == played_move.to_square
    board_start = board_before_ply if is_recapture else board_after_ply
    board_end = board_after_ply.copy()

    for idx, uci in enumerate(best_pv):
        move = chess.Move.from_uci(uci)
        if move not in board_end.legal_moves:
            break
        is_tactical = board_end.is_capture(move) or move.promotion is not None
        if idx > 0 and not is_tactical:
            break
        board_end.push(move)

    material_notes = analyze_material(board_start, board_end)
    if is_recapture:
        material_notes = [_invert_material_perspective(note) for note in material_notes]

    raw_notes = [
        *material_notes,
        *analyze_motifs(board_after_ply, first_reply),
    ]
    return tuple(
        TacticalNote(
            category=note.category,
            code=f"allows_{note.code}",
            impact=_flip_impact(note.impact),
            details=note.details,
        )
        for note in raw_notes
    )
