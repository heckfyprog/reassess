from collections.abc import Callable

import chess

from reassess.games import GameRecord, Ply
from reassess.strategy.imbalances.minor_pieces import analyze_minor_pieces
from reassess.strategy.imbalances.pawns import analyze_pawn_structures
from reassess.strategy.models import ImbalanceNote, StrategyLayer

Detector = Callable[[chess.Board, chess.Board], list[ImbalanceNote]]

DETECTORS: tuple[Detector, ...] = (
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


def analyze_strategy(record: GameRecord) -> tuple[StrategyLayer, ...]:
    plies = record.plies
    if not plies:
        return ()

    layers: list[StrategyLayer] = []
    for ply in plies:
        board_before = chess.Board(ply.fen_before)
        board_after = chess.Board(ply.fen_after)
        notes = detect_window_imbalances(board_before, board_after)
        layers.append(StrategyLayer(ply_number=ply.number, notes=notes))

    return tuple(layers)
