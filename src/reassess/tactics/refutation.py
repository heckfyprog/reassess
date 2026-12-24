import chess

from reassess.games import Ply
from reassess.tactics.material import analyze_material
from reassess.tactics.models import TacticalImpact, TacticalNote
from reassess.tactics.motifs import analyze_motifs


def _flip_impact(impact: TacticalImpact) -> TacticalImpact:
    if impact == TacticalImpact.POSITIVE:
        return TacticalImpact.NEGATIVE
    if impact == TacticalImpact.NEGATIVE:
        return TacticalImpact.POSITIVE
    return TacticalImpact.NEUTRAL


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

    raw_notes = [
        *analyze_material(board_start, board_end),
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
