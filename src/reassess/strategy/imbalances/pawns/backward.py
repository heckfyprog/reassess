from typing import Literal

import chess

from reassess.strategy.context import BoardContext, relative_rank
from reassess.strategy.imbalances.pawns._common import (
    format_squares,
    moved_piece_squares,
    note,
    pawn_step,
)
from reassess.strategy.imbalances.pawns.isolated import is_isolated
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote

BackwardPawnType = Literal["temporary", "compensated", "weak"]


def is_backward(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    if is_isolated(ctx, square, color):
        return False
    step = pawn_step(color)
    stop_sq = square + step
    if not 0 <= stop_sq < 64:
        return False
    side = ctx.side(color)
    opp = ctx.opponent(color)
    if side.can_pawn_control(stop_sq):
        return False
    if stop_sq in opp.pawn_attacks:
        return True

    f = chess.square_file(square)
    double_sq = stop_sq + step
    return (
        relative_rank(square, color) == 1
        and opp.pawn_count_on_file(f) == 0
        and 0 <= double_sq < 64
        and not side.can_pawn_control(double_sq)
        and double_sq in opp.pawn_attacks
    )


def classify_backward_pawns(
    ctx: BoardContext,
    color: chess.Color,
) -> dict[chess.Square, BackwardPawnType]:
    side = ctx.side(color)
    opp = ctx.opponent(color)
    board = ctx.board
    step = pawn_step(color)

    my_bishops = len(board.pieces(chess.BISHOP, color))
    opp_bishops = len(board.pieces(chess.BISHOP, opp.color))
    has_bishop_pair_edge = my_bishops == 2 and opp_bishops < 2

    result: dict[chess.Square, BackwardPawnType] = {}

    for pawns in side.pawns_by_file:
        for sq in pawns:
            if not is_backward(ctx, sq, color):
                continue

            stop_sq = sq + step
            rel_rank = relative_rank(sq, color)
            f = chess.square_file(sq)
            half_open_for_opp = opp.pawn_count_on_file(f) == 0

            p_type: BackwardPawnType
            if rel_rank == 1:
                double_sq = stop_sq + step
                double_blocked = (
                    0 <= double_sq < 64
                    and (p := board.piece_at(double_sq)) is not None
                    and p.color == opp.color
                )
                if opp.attack_counts[stop_sq] == 0 and not double_blocked:
                    p_type = "temporary"
                else:
                    p_type = "weak"
            else:
                well_defended = side.attack_counts[sq] >= opp.attack_counts[sq]
                contests_stop = side.attack_counts[stop_sq] >= 1
                if well_defended and (
                    contests_stop or has_bishop_pair_edge or not half_open_for_opp
                ):
                    p_type = "compensated"
                else:
                    p_type = "weak"

            result[sq] = p_type

    return result


def analyze_backward_pawns(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover
    notes: list[ImbalanceNote] = []

    my_before = classify_backward_pawns(ctx_before, mover)
    my_after = classify_backward_pawns(ctx_after, mover)
    opp_before = classify_backward_pawns(ctx_before, opp)
    opp_after = classify_backward_pawns(ctx_after, opp)

    new_my_bw = [sq for sq in my_after if sq not in my_before]
    if new_my_bw:
        p_type = my_after[new_my_bw[0]]
        impact = ImbalanceImpact.NEGATIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
        details: dict[str, str] = {"squares": format_squares(new_my_bw)}
        if len(new_my_bw) == 1:
            details["pawn_type"] = p_type
        notes.append(note("created_backward_pawn", impact, details))

    new_opp_bw = [sq for sq in opp_after if sq not in opp_before]
    if new_opp_bw:
        p_type = opp_after[new_opp_bw[0]]
        impact = ImbalanceImpact.POSITIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
        details_opp: dict[str, str] = {"squares": format_squares(new_opp_bw)}
        if len(new_opp_bw) == 1:
            details_opp["pawn_type"] = p_type
        notes.append(note("created_opp_backward_pawn", impact, details_opp))

    for bw_sq in sorted(my_before):
        if bw_sq in my_after:
            continue
        f = chess.square_file(bw_sq)
        after_pawns = ctx_after.side(mover).pawns_on_file(f)
        advanced = [
            sq
            for sq in after_pawns
            if relative_rank(sq, mover) > relative_rank(bw_sq, mover) and sq not in my_after
        ]
        if advanced:
            notes.append(
                note(
                    "backward_pawn_eliminated",
                    ImbalanceImpact.POSITIVE,
                    {"square": chess.square_name(advanced[-1])},
                )
            )

    opp_step = pawn_step(opp)
    my_side_before = ctx_before.side(mover)
    my_side_after = ctx_after.side(mover)
    new_rooks = moved_piece_squares(ctx_before.board, ctx_after.board, chess.ROOK, mover)

    for opp_bw in sorted(opp_after):
        if opp_bw not in opp_before:
            continue
        f = chess.square_file(opp_bw)
        stop_sq = opp_bw + opp_step
        if 0 <= stop_sq < 64:
            if stop_sq in my_side_after.pawn_attacks and stop_sq not in my_side_before.pawn_attacks:
                notes.append(
                    note(
                        "backward_pawn_fixed",
                        ImbalanceImpact.POSITIVE,
                        {"pawn": chess.square_name(opp_bw)},
                    )
                )

            p_before = ctx_before.board.piece_at(stop_sq)
            p_after = ctx_after.board.piece_at(stop_sq)
            was_blockaded = p_before is not None and p_before.color == mover
            now_blockaded = p_after is not None and p_after.color == mover
            if now_blockaded and not was_blockaded:
                notes.append(
                    note(
                        "backward_pawn_blockaded",
                        ImbalanceImpact.POSITIVE,
                        {
                            "square": chess.square_name(stop_sq),
                            "pawn": chess.square_name(opp_bw),
                        },
                    )
                )

        rook_added_on_file = my_side_after.pawn_count_on_file(f) == 0 and any(
            chess.square_file(r_sq) == f for r_sq in new_rooks
        )
        if (
            my_side_after.attack_counts[opp_bw] > my_side_before.attack_counts[opp_bw]
            or rook_added_on_file
        ):
            notes.append(
                note(
                    "backward_pawn_targeted",
                    ImbalanceImpact.POSITIVE,
                    {"square": chess.square_name(opp_bw)},
                )
            )

    return notes
