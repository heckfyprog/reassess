from collections.abc import Callable

import chess

from reassess.games import GameRecord
from reassess.strategy.context import BoardContext, build_context
from reassess.strategy.imbalances.minor_pieces import analyze_minor_pieces
from reassess.strategy.imbalances.pawns import analyze_pawn_structures
from reassess.strategy.models import ImbalanceNote, StrategyLayer

Detector = Callable[[BoardContext, BoardContext], list[ImbalanceNote]]

DETECTORS: tuple[Detector, ...] = (
    analyze_minor_pieces,
    analyze_pawn_structures,
)


def _detect_context_imbalances(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> tuple[ImbalanceNote, ...]:
    notes: list[ImbalanceNote] = []
    for detector in DETECTORS:
        notes.extend(detector(ctx_before, ctx_after))
    return tuple(notes)


def detect_window_imbalances(
    board_before: chess.Board,
    board_after: chess.Board,
) -> tuple[ImbalanceNote, ...]:
    return _detect_context_imbalances(
        build_context(board_before),
        build_context(board_after),
    )


def analyze_strategy(record: GameRecord) -> tuple[StrategyLayer, ...]:
    plies = record.plies
    if not plies:
        return ()

    layers: list[StrategyLayer] = []
    ctx_before = build_context(chess.Board(plies[0].fen_before))

    for ply in plies:
        ctx_after = build_context(chess.Board(ply.fen_after))
        notes = _detect_context_imbalances(ctx_before, ctx_after)
        layers.append(StrategyLayer(ply_number=ply.number, notes=notes))
        ctx_before = ctx_after

    return tuple(layers)
