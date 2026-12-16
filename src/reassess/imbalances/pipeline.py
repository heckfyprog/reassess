from collections.abc import Callable, Iterator

import chess

from reassess.imbalances.material import analyze_material
from reassess.imbalances.minor_pieces import analyze_minor_pieces
from reassess.models import GameRecord, ImbalanceLayer, ImbalanceNote, Ply

Detector = Callable[[chess.Board, chess.Board], list[ImbalanceNote]]

DETECTORS: tuple[Detector, ...] = (
    analyze_material,
    analyze_minor_pieces,
)


def _capture_square(ply: Ply) -> chess.Square | None:
    board = chess.Board(ply.fen_before)
    move = chess.Move.from_uci(ply.uci)
    if board.is_capture(move) or move.promotion is not None:
        return move.to_square
    return None


def _iter_windows(plies: tuple[Ply, ...]) -> Iterator[tuple[int, int]]:
    squares = [_capture_square(ply) for ply in plies]
    total = len(plies)
    i = 0

    while i < total:
        end = i
        sq = squares[i]
        if sq is not None:
            while end + 1 < total and squares[end + 1] == sq:
                end += 1
        yield i, end
        i = end + 1


def detect_window_imbalances(
    board_before: chess.Board,
    board_after: chess.Board,
) -> tuple[ImbalanceNote, ...]:
    notes: list[ImbalanceNote] = []
    for detector in DETECTORS:
        notes.extend(detector(board_before, board_after))
    return tuple(notes)


def analyze_imbalances(record: GameRecord) -> tuple[ImbalanceLayer, ...]:
    plies = record.plies
    if not plies:
        return ()

    notes_by_idx: list[tuple[ImbalanceNote, ...]] = [() for _ in plies]

    for start, end in _iter_windows(plies):
        board_before = chess.Board(plies[start].fen_before)
        board_after = chess.Board(plies[end].fen_after)
        notes_by_idx[start] = detect_window_imbalances(board_before, board_after)

    return tuple(
        ImbalanceLayer(ply_number=ply.number, notes=notes)
        for ply, notes in zip(plies, notes_by_idx, strict=True)
    )
