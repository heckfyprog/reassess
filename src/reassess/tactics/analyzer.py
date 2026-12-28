import chess

from reassess.games import GameRecord, Ply
from reassess.tactics.material import analyze_material
from reassess.tactics.models import TacticalLayer
from reassess.tactics.motifs import analyze_motifs
from reassess.tactics.refutation import detect_refutation_notes


def _same_square_recaptures(
    plies: tuple[Ply, ...],
    start_idx: int,
    target_square: chess.Square,
) -> tuple[str, ...]:
    followups: list[str] = []
    for next_ply in plies[start_idx + 1 :]:
        board = chess.Board(next_ply.fen_before)
        move = chess.Move.from_uci(next_ply.uci)
        if not board.is_capture(move) or move.to_square != target_square:
            break
        followups.append(next_ply.uci)
    return tuple(followups)


def get_board_after(board: chess.Board, best_line: tuple[str, ...] | None) -> chess.Board:
    board = board.copy()
    if not best_line:
        return board

    for m in best_line:
        move = chess.Move.from_uci(m)
        if move not in board.legal_moves:
            break
        if not (board.is_capture(move) or move.promotion is not None):
            break
        board.push(move)

    return board


def analyze_tactics(
    record: GameRecord,
    best_pv: tuple[tuple[str, ...], ...] = (),
    bad_plies: set[int] | None = None,
) -> tuple[TacticalLayer, ...]:
    plies = record.plies
    if not plies:
        return ()

    bad_set = bad_plies or set()
    layers: list[TacticalLayer] = []
    prev_capture_square: chess.Square | None = None

    for idx, ply in enumerate(plies):
        board_before = chess.Board(ply.fen_before)
        played_move = chess.Move.from_uci(ply.uci)
        is_capture = board_before.is_capture(played_move)
        is_recapture = is_capture and played_move.to_square == prev_capture_square

        best_pv_line = best_pv[idx] if idx < len(best_pv) else ()
        material_line = (
            best_pv_line
            if best_pv_line
            else (_same_square_recaptures(plies, idx, played_move.to_square) if is_capture else ())
        )
        board_after = get_board_after(chess.Board(ply.fen_after), material_line)

        material_notes = () if is_recapture else tuple(analyze_material(board_before, board_after))
        notes = (
            *material_notes,
            *analyze_motifs(board_before, played_move),
        )
        ref_notes = detect_refutation_notes(ply, best_pv_line) if ply.number in bad_set else ()
        layers.append(
            TacticalLayer(
                ply_number=ply.number,
                notes=notes,
                refutation_notes=ref_notes,
            )
        )
        prev_capture_square = played_move.to_square if is_capture else None
    return tuple(layers)
