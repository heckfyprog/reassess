from typing import Literal

import chess

from reassess.strategy.context import BoardContext, relative_rank
from reassess.strategy.models import ImbalanceNote

KnightType = Literal["passive", "active", "superior", "winning"]
STRONG_KNIGHTS: tuple[KnightType, ...] = ("active", "superior", "winning")


def is_knight_outpost(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    return ctx.is_outpost_square(square, color)


def classify_knights(ctx: BoardContext, color: chess.Color) -> dict[chess.Square, KnightType]:
    result: dict[chess.Square, KnightType] = {}
    for sq in ctx.board.pieces(chess.KNIGHT, color):
        rel_rank = relative_rank(sq, color)
        outpost = is_knight_outpost(ctx, sq, color)
        if rel_rank <= 3:
            result[sq] = "superior" if outpost else "passive"
        elif rel_rank == 4:
            result[sq] = "superior" if outpost else "active"
        elif rel_rank == 5:
            result[sq] = "winning" if outpost else "superior"
        else:
            result[sq] = "winning"
    return result


def analyze_knights(ctx_before: BoardContext, ctx_after: BoardContext) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []

    return notes
