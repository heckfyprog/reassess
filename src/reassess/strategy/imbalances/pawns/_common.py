from collections.abc import Iterable, Mapping

import chess

from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)

CENTRAL_FILES: frozenset[int] = frozenset((2, 3, 4, 5))  # c, d, e, f


def note(
    code: str,
    impact: ImbalanceImpact,
    details: Mapping[str, ImbalanceDetailValue] | None = None,
) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.PAWN_STRUCTURE,
        code=code,
        impact=impact,
        details=dict(details) if details is not None else None,
    )


def format_squares(squares: Iterable[chess.Square]) -> str:
    return ", ".join(chess.square_name(sq) for sq in sorted(squares))


def pawn_step(color: chess.Color) -> int:
    return 8 if color == chess.WHITE else -8


def is_light_square(square: chess.Square) -> bool:
    return (chess.square_file(square) + chess.square_rank(square)) % 2 == 1


def pawn_capture_squares(
    square: chess.Square,
    color: chess.Color,
) -> tuple[chess.Square, ...]:
    rank = chess.square_rank(square) + (1 if color == chess.WHITE else -1)
    if not 0 <= rank <= 7:
        return ()
    file_idx = chess.square_file(square)
    squares: list[chess.Square] = []
    for df in (-1, 1):
        nf = file_idx + df
        if 0 <= nf <= 7:
            squares.append(chess.square(nf, rank))
    return tuple(squares)


def minor_count(board: chess.Board, color: chess.Color) -> int:
    return len(board.pieces(chess.KNIGHT, color)) + len(board.pieces(chess.BISHOP, color))


def moved_piece_squares(
    board_before: chess.Board,
    board_after: chess.Board,
    piece_type: chess.PieceType,
    color: chess.Color,
) -> chess.SquareSet:
    return board_after.pieces(piece_type, color) - board_before.pieces(piece_type, color)
