import chess

from reassess.games import GameRecord
from reassess.tactics.material import analyze_material
from reassess.tactics.models import TacticalLayer
from reassess.tactics.motifs import analyze_motifs
from reassess.tactics.refutation import detect_refutation_notes


def get_board_after(board: chess.Board, best_line: tuple[str, ...] | None) -> chess.Board:
    board = board.copy()
    if not best_line:
        return board

    for m in best_line:
        move = chess.Move.from_uci(m)
        if move not in board.legal_moves:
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

    for idx, ply in enumerate(plies):
        board_before = chess.Board(ply.fen_before)
        played_move = chess.Move.from_uci(ply.uci)
        best_pv_line = best_pv[idx] if idx < len(best_pv) else ()
        board_after = get_board_after(chess.Board(ply.fen_after), best_pv_line)
        notes = (
            *analyze_material(board_before, board_after),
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

    return tuple(layers)
