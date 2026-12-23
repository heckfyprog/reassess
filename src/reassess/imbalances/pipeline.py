from collections.abc import Callable

import chess

from reassess.imbalances.material import analyze_material
from reassess.imbalances.minor_pieces import analyze_minor_pieces
from reassess.imbalances.pawn_structures import analyze_pawn_structures
from reassess.models import GameRecord, ImbalanceLayer, ImbalanceNote, Ply

Detector = Callable[[chess.Board, chess.Board], list[ImbalanceNote]]

DETECTORS: tuple[Detector, ...] = (
    analyze_material,
    analyze_minor_pieces,
    analyze_pawn_structures,
)


def _capture_square(ply: Ply) -> chess.Square | None:
    board = chess.Board(ply.fen_before)
    move = chess.Move.from_uci(ply.uci)
    if board.is_capture(move) or move.promotion is not None:
        return move.to_square
    return None


def detect_window_imbalances(
    board_before: chess.Board,
    board_after: chess.Board,
) -> tuple[ImbalanceNote, ...]:
    notes: list[ImbalanceNote] = []
    for detector in DETECTORS:
        notes.extend(detector(board_before, board_after))
    return tuple(notes)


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


def analyze_imbalances(
    record: GameRecord, best_pv: tuple[tuple[str, ...], ...]
) -> tuple[ImbalanceLayer, ...]:
    plies = record.plies
    if not plies:
        return ()

    notes_by_idx: list[tuple[ImbalanceNote, ...]] = [() for _ in plies]

    for idx, ply in enumerate(plies):
        board_before = chess.Board(ply.fen_before)
        best_pv_line = best_pv[idx] if idx < len(best_pv) else None
        board_after = get_board_after(chess.Board(ply.fen_after), best_pv_line)
        notes_by_idx[idx] = detect_window_imbalances(board_before, board_after)

    return tuple(
        ImbalanceLayer(ply_number=ply.number, notes=notes)
        for ply, notes in zip(plies, notes_by_idx, strict=True)
    )
