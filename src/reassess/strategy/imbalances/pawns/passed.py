from typing import Literal

import chess

from reassess.strategy.context import BoardContext, relative_rank
from reassess.strategy.imbalances.pawns._common import (
    format_squares,
    minor_count,
    moved_piece_squares,
    note,
    pawn_step,
)
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote

PassedPawnType = Literal["strong", "blockaded", "weak"]


def is_passed(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    f = chess.square_file(square)
    side = ctx.side(color)
    opp = ctx.opponent(color)
    own_on_file = side.pawns_on_file(f)
    if not own_on_file or own_on_file[-1] != square:
        return False
    my_rank = relative_rank(square, color)
    if any(relative_rank(opp_sq, color) > my_rank for opp_sq in opp.pawns_on_file(f)):
        return False
    return not opp.can_pawn_control(square)


def classify_passed_pawns(
    ctx: BoardContext,
    color: chess.Color,
) -> dict[chess.Square, PassedPawnType]:
    side = ctx.side(color)
    opp = ctx.opponent(color)
    board = ctx.board
    step = pawn_step(color)
    result: dict[chess.Square, PassedPawnType] = {}

    for pawns in side.pawns_by_file:
        if not pawns:
            continue
        front = pawns[-1]
        if not is_passed(ctx, front, color):
            continue

        stop_sq = front + step
        blocker = board.piece_at(stop_sq) if 0 <= stop_sq < 64 else None
        is_protected = front in side.pawn_attacks

        p_type: PassedPawnType
        if blocker is not None and blocker.color == opp.color:
            if blocker.piece_type == chess.KING and is_protected and ctx.phase == "endgame":
                p_type = "strong"
            else:
                p_type = "blockaded"
        elif not is_protected and opp.attack_counts[front] > side.attack_counts[front]:
            p_type = "weak"
        else:
            p_type = "strong"

        result[front] = p_type

    return result


def _easily_blockadable(
    ctx: BoardContext,
    passer_sq: chess.Square,
    passer_color: chess.Color,
) -> bool:
    defender = not passer_color
    step = pawn_step(passer_color)
    stop_sq = passer_sq + step
    if not 0 <= stop_sq < 64:
        return False
    if relative_rank(passer_sq, passer_color) >= 5:
        return False
    if stop_sq in ctx.side(passer_color).pawn_attacks:
        return False
    if ctx.side(defender).attack_counts[stop_sq] <= ctx.side(passer_color).attack_counts[stop_sq]:
        return False
    board = ctx.board
    for pt in (chess.KNIGHT, chess.BISHOP):
        for sq in board.pieces(pt, defender):
            if stop_sq in board.attacks(sq):
                return True
    return False


def _front_squares(square: chess.Square, color: chess.Color) -> list[chess.Square]:
    step = pawn_step(color)
    sq = square + step
    squares: list[chess.Square] = []
    while 0 <= sq < 64:
        squares.append(sq)
        sq += step
    return squares


def _has_new_pin(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
    opp: chess.Color,
) -> bool:
    for sq in chess.SquareSet(ctx_after.board.occupied_co[opp]):
        if ctx_after.board.is_pinned(opp, sq) and not ctx_before.board.is_pinned(opp, sq):
            return True
    return False


def analyze_passed_pawns(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover
    notes: list[ImbalanceNote] = []

    my_before = classify_passed_pawns(ctx_before, mover)
    my_after = classify_passed_pawns(ctx_after, mover)
    opp_before = classify_passed_pawns(ctx_before, opp)
    opp_after = classify_passed_pawns(ctx_after, opp)

    my_before_files = {chess.square_file(sq): sq for sq in my_before}
    opp_before_files = {chess.square_file(sq): sq for sq in opp_before}

    new_my_passed = [sq for sq in my_after if chess.square_file(sq) not in my_before_files]
    if new_my_passed:
        details: dict[str, str] = {"squares": format_squares(new_my_passed)}
        if len(new_my_passed) == 1:
            details["pawn_type"] = my_after[new_my_passed[0]]
        notes.append(note("created_passed_pawn", ImbalanceImpact.POSITIVE, details))

    new_opp_passed = [
        sq
        for sq in opp_after
        if chess.square_file(sq) not in opp_before_files
        and opp_after[sq] == "strong"
        and not _easily_blockadable(ctx_after, sq, opp)
    ]
    if new_opp_passed:
        details_opp: dict[str, str] = {"squares": format_squares(new_opp_passed)}
        if len(new_opp_passed) == 1:
            details_opp["pawn_type"] = opp_after[new_opp_passed[0]]
        notes.append(note("allowed_passed_pawn", ImbalanceImpact.NEGATIVE, details_opp))

    my_minors_before = minor_count(ctx_before.board, mover)
    my_minors_after = minor_count(ctx_after.board, mover)
    opp_minors_before = minor_count(ctx_before.board, opp)
    opp_minors_after = minor_count(ctx_after.board, opp)
    last_minor_traded = (
        my_minors_after < my_minors_before
        and opp_minors_after < opp_minors_before
        and opp_minors_after == 0
    )

    last_minor_attacked = False
    if opp_minors_after == 1:
        opp_minor_sq = next(
            iter(
                ctx_after.board.pieces(chess.KNIGHT, opp)
                | ctx_after.board.pieces(chess.BISHOP, opp)
            )
        )
        for pt in (chess.KNIGHT, chess.BISHOP):
            for new_sq in moved_piece_squares(ctx_before.board, ctx_after.board, pt, mover):
                if opp_minor_sq in ctx_after.board.attacks(new_sq):
                    last_minor_attacked = True
                    break

    for sq_after in sorted(my_after):
        f = chess.square_file(sq_after)
        sq_before = my_before_files.get(f)
        if sq_before is None:
            continue

        if (
            relative_rank(sq_after, mover) > relative_rank(sq_before, mover)
            and relative_rank(sq_after, mover) >= 4
        ):
            notes.append(
                note(
                    "passed_pawn_advanced",
                    ImbalanceImpact.POSITIVE,
                    {"square": chess.square_name(sq_after)},
                )
            )

        for path_sq in _front_squares(sq_after, mover):
            b_before = ctx_before.board.piece_at(path_sq)
            b_after = ctx_after.board.piece_at(path_sq)
            was_opp_blocker = b_before is not None and b_before.color == opp
            now_opp_blocker = b_after is not None and b_after.color == opp
            if was_opp_blocker and not now_opp_blocker:
                notes.append(
                    note(
                        "passed_pawn_blockade_broken",
                        ImbalanceImpact.POSITIVE,
                        {
                            "square": chess.square_name(path_sq),
                            "pawn": chess.square_name(sq_after),
                        },
                    )
                )
                break

        if last_minor_traded or last_minor_attacked:
            notes.append(
                note(
                    "passed_pawn_minor_trade",
                    ImbalanceImpact.POSITIVE,
                    {"pawn": chess.square_name(sq_after)},
                )
            )

    opp_step = pawn_step(opp)
    pinned_opp_piece = _has_new_pin(ctx_before, ctx_after, opp)

    for opp_sq in sorted(opp_after):
        if chess.square_file(opp_sq) not in opp_before_files:
            continue
        stop_sq = opp_sq + opp_step
        if not 0 <= stop_sq < 64:
            continue
        p_before = ctx_before.board.piece_at(stop_sq)
        p_after = ctx_after.board.piece_at(stop_sq)
        was_my_blocker = p_before is not None and p_before.color == mover
        now_my_blocker = p_after is not None and p_after.color == mover

        if now_my_blocker and not was_my_blocker:
            notes.append(
                note(
                    "passed_pawn_blockaded",
                    ImbalanceImpact.POSITIVE,
                    {
                        "square": chess.square_name(stop_sq),
                        "pawn": chess.square_name(opp_sq),
                    },
                )
            )
        elif now_my_blocker and was_my_blocker and pinned_opp_piece:
            notes.append(
                note(
                    "passed_pawn_blockade_maintained",
                    ImbalanceImpact.POSITIVE,
                    {"pawn": chess.square_name(opp_sq)},
                )
            )

    return notes
