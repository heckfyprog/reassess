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
from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)

BishopType = Literal["good", "bad", "active"]
BishopColor = SquareColor
KnightType = Literal["passive", "active", "superior", "winning"]

STRONG_BISHOPS: tuple[BishopType, ...] = ("good", "active")
STRONG_KNIGHTS: tuple[KnightType, ...] = ("active", "superior", "winning")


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


def _classify_bishops(ctx: BoardContext, color: chess.Color) -> dict[BishopColor, BishopType]:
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


def _is_knight_outpost(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    return ctx.is_outpost_square(square, color)


def _classify_knights(ctx: BoardContext, color: chess.Color) -> dict[chess.Square, KnightType]:
    result: dict[chess.Square, KnightType] = {}
    for sq in ctx.board.pieces(chess.KNIGHT, color):
        rel_rank = relative_rank(sq, color)
        outpost = _is_knight_outpost(ctx, sq, color)
        if rel_rank <= 3:
            result[sq] = "superior" if outpost else "passive"
        elif rel_rank == 4:
            result[sq] = "superior" if outpost else "active"
        elif rel_rank == 5:
            result[sq] = "winning" if outpost else "superior"
        else:
            result[sq] = "winning"
    return result


def _describe_lost_minor(
    ctx: BoardContext,
    color: chess.Color,
    lost_bishops: list[BishopColor],
    lost_knights: list[chess.Square],
) -> tuple[str, str, bool] | None:
    if len(lost_bishops) == 1 and not lost_knights:
        b_col = lost_bishops[0]
        b_type = _classify_bishops(ctx, color)[b_col]
        return f"{b_col}_bishop", b_type, b_type in STRONG_BISHOPS

    if len(lost_knights) == 1 and not lost_bishops:
        k_sq = lost_knights[0]
        k_type = _classify_knights(ctx, color)[k_sq]
        return "knight", k_type, k_type in STRONG_KNIGHTS

    return None


def _note(
    code: str,
    impact: ImbalanceImpact,
    details: dict[str, ImbalanceDetailValue] | None = None,
) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.MINOR_PIECES,
        code=code,
        impact=impact,
        details=details,
    )


def analyze_minor_pieces(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    board_before = ctx_before.board
    board_after = ctx_after.board
    mover = board_before.turn
    opponent = not mover

    notes: list[ImbalanceNote] = []

    my_b_before = _classify_bishops(ctx_before, mover)
    my_b_after = _classify_bishops(ctx_after, mover)
    opp_b_before = _classify_bishops(ctx_before, opponent)
    opp_b_after = _classify_bishops(ctx_after, opponent)

    if len(my_b_before) < 2 and len(my_b_after) == 2:
        notes.append(_note("bishop_pair_gained", ImbalanceImpact.POSITIVE))
    elif len(my_b_before) == 2 and len(my_b_after) < 2 and len(opp_b_after) == 2:
        notes.append(_note("bishop_pair_lost", ImbalanceImpact.NEGATIVE))
    elif len(opp_b_before) == 2 and len(opp_b_after) < 2 and len(my_b_after) == 2:
        notes.append(_note("won_bishop_pair", ImbalanceImpact.POSITIVE))

    my_k_before = _classify_knights(ctx_before, mover)
    my_k_after = _classify_knights(ctx_after, mover)
    for sq, k_type in sorted(my_k_after.items()):
        if sq not in my_k_before and _is_knight_outpost(ctx_after, sq, mover):
            notes.append(
                _note(
                    "knight_outpost",
                    ImbalanceImpact.POSITIVE,
                    {"square": chess.square_name(sq), "knight_type": k_type},
                )
            )

    my_lost_b: list[BishopColor] = [c for c in my_b_before if c not in my_b_after]
    opp_lost_b: list[BishopColor] = [c for c in opp_b_before if c not in opp_b_after]
    my_lost_k = sorted(
        board_before.pieces(chess.KNIGHT, mover) - board_after.pieces(chess.KNIGHT, mover)
    )
    opp_lost_k = sorted(
        board_before.pieces(chess.KNIGHT, opponent) - board_after.pieces(chess.KNIGHT, opponent)
    )

    my_lost = _describe_lost_minor(ctx_before, mover, my_lost_b, my_lost_k)
    opp_lost = _describe_lost_minor(ctx_before, opponent, opp_lost_b, opp_lost_k)
    if my_lost is None or opp_lost is None:
        return notes

    my_piece, my_type, my_strong = my_lost
    opp_piece, opp_type, opp_strong = opp_lost
    center = ctx_after.center
    details: dict[str, ImbalanceDetailValue] = {
        "my_piece": my_piece,
        "my_type": my_type,
        "opp_piece": opp_piece,
        "opp_type": opp_type,
        "center": center,
    }

    if not my_strong and opp_strong:
        notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif my_strong and not opp_strong:
        notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
    elif my_strong and opp_strong and center == "open":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif not my_strong and not opp_strong and center == "closed":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))

    return notes
