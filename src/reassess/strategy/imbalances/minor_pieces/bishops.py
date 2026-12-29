from typing import Literal

import chess

from reassess.strategy.context import (
    CORE_CENTER_FILES,
    BoardContext,
    SquareColor,
    is_light_square,
    relative_rank,
    square_color,
)
from reassess.strategy.models import ImbalanceNote

BishopType = Literal["good", "bad", "active"]
BishopColor = SquareColor
STRONG_BISHOPS: tuple[BishopType, ...] = ("good", "active")


def _is_active_bishop(ctx: BoardContext, bishop: chess.Square, color: chess.Color) -> bool:
    board = ctx.board
    opp = ctx.opponent(color)

    attacks = board.attacks(bishop)
    for sq in attacks & board.occupied_co[opp.color]:
        if board.is_pinned(opp.color, sq) and bishop in board.pin(opp.color, sq):
            return True

    safe_moves = attacks & ~board.occupied_co[color] & ~opp.pawn_attacks
    if len(safe_moves) >= 6:
        return True

    return relative_rank(bishop, color) >= 4 and len(safe_moves) >= 3


def classify_bishops(ctx: BoardContext, color: chess.Color) -> dict[BishopColor, BishopType]:
    light_pawns = 0
    dark_pawns = 0

    for file_idx, pawns in enumerate(ctx.side(color).pawns_by_file):
        weight = 2 if file_idx in CORE_CENTER_FILES else 1
        for pawn in pawns:
            if is_light_square(pawn):
                light_pawns += weight
            else:
                dark_pawns += weight

    result: dict[BishopColor, BishopType] = {}
    for bishop in ctx.board.pieces(chess.BISHOP, color):
        b_color = square_color(bishop)
        same_color_pawns = light_pawns if b_color == "light" else dark_pawns
        b_type: BishopType
        if same_color_pawns < 4:
            b_type = "good"
        elif _is_active_bishop(ctx, bishop, color):
            b_type = "active"
        else:
            b_type = "bad"

        if b_color not in result or b_type == "bad":
            result[b_color] = b_type

    return result


def analyze_bishops(ctx_before: BoardContext, ctx_after: BoardContext) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []

    return notes
