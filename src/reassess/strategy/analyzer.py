from collections.abc import Callable, Iterator

import chess

from reassess.games import GameRecord, Ply
from reassess.strategy.context import BoardContext, build_context
from reassess.strategy.imbalances.minor_pieces import analyze_minor_pieces
from reassess.strategy.imbalances.pawns import analyze_pawn_structures
from reassess.strategy.models import ImbalanceNote, StrategyLayer

Detector = Callable[[BoardContext, BoardContext], list[ImbalanceNote]]

DETECTORS: tuple[Detector, ...] = (
    analyze_minor_pieces,
    analyze_pawn_structures,
)


def _capture_square(board_before: chess.Board, uci: str) -> chess.Square | None:
    move = chess.Move.from_uci(uci)
    if board_before.is_capture(move) or move.promotion is not None:
        return move.to_square
    return None


def _iter_windows(
    plies: tuple[Ply, ...],
    contexts: list[BoardContext],
) -> Iterator[tuple[int, int]]:
    start = 0
    total = len(plies)
    while start < total:
        sq = _capture_square(contexts[start].board, plies[start].uci)
        end = start
        if sq is not None:
            while (
                end + 1 < total
                and _capture_square(contexts[end + 1].board, plies[end + 1].uci) == sq
            ):
                end += 1
        yield start, end
        start = end + 1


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

    contexts = [build_context(chess.Board(plies[0].fen_before))]
    contexts.extend(build_context(chess.Board(ply.fen_after)) for ply in plies)

    notes_by_idx: list[tuple[ImbalanceNote, ...]] = [() for _ in plies]
    for start, end in _iter_windows(plies, contexts):
        notes_by_idx[start] = _detect_context_imbalances(
            contexts[start],
            contexts[end + 1],
        )

    return tuple(
        StrategyLayer(ply_number=ply.number, notes=notes)
        for ply, notes in zip(plies, notes_by_idx, strict=True)
    )
