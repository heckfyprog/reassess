from typing import Literal

import chess

from reassess.strategy.context import BoardContext, relative_rank
from reassess.strategy.imbalances.pawns._common import (
    CENTRAL_FILES,
    format_squares,
    minor_count,
    moved_piece_squares,
    note,
    pawn_capture_squares,
    pawn_step,
)
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote

IsolatedPawnType = Literal["dynamic", "compensated", "weak"]


def is_isolated(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    f = chess.square_file(square)
    side = ctx.side(color)
    return side.pawn_count_on_file(f - 1) == 0 and side.pawn_count_on_file(f + 1) == 0


def classify_isolated_pawns(
    ctx: BoardContext,
    color: chess.Color,
) -> dict[chess.Square, IsolatedPawnType]:
    side = ctx.side(color)
    opp = ctx.opponent(color)
    board = ctx.board
    step = pawn_step(color)
    my_minors = minor_count(board, color)
    my_knights = len(board.pieces(chess.KNIGHT, color))
    result: dict[chess.Square, IsolatedPawnType] = {}

    for f, pawns in enumerate(side.pawns_by_file):
        if not pawns:
            continue
        if side.pawn_count_on_file(f - 1) != 0 or side.pawn_count_on_file(f + 1) != 0:
            continue

        is_central = f in CENTRAL_FILES
        for sq in pawns:
            rel_rank = relative_rank(sq, color)
            stop_sq = sq + step
            blocker = board.piece_at(stop_sq) if 0 <= stop_sq < 64 else None
            is_blockaded = blocker is not None and blocker.color == opp.color

            opp_atks = opp.attack_counts[sq]
            own_defs = side.attack_counts[sq]
            under_pressure = opp_atks > own_defs or (opp_atks >= 2 and rel_rank < 4)

            p_type: IsolatedPawnType
            if not is_central or my_minors <= 1 or under_pressure:
                p_type = "weak"
            elif not is_blockaded and (rel_rank >= 4 or (my_minors >= 3 and my_knights >= 1)):
                p_type = "dynamic"
            elif my_minors >= 3:
                p_type = "compensated"
            else:
                p_type = "weak"

            result[sq] = p_type

    return result


def _offered_last_minor_trade(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
    mover: chess.Color,
) -> bool:
    opp = not mover
    if minor_count(ctx_after.board, opp) != 1:
        return False
    opp_minors = ctx_after.board.pieces(chess.KNIGHT, opp) | ctx_after.board.pieces(
        chess.BISHOP, opp
    )
    opp_sq = next(iter(opp_minors))
    opp_attacks = ctx_after.board.attacks(opp_sq)
    for pt in (chess.KNIGHT, chess.BISHOP):
        for new_sq in moved_piece_squares(ctx_before.board, ctx_after.board, pt, mover):
            if opp_sq in ctx_after.board.attacks(new_sq) and new_sq in opp_attacks:
                return True
    return False


def analyze_isolated_pawns(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover
    notes: list[ImbalanceNote] = []

    my_before = classify_isolated_pawns(ctx_before, mover)
    my_after = classify_isolated_pawns(ctx_after, mover)
    opp_before = classify_isolated_pawns(ctx_before, opp)
    opp_after = classify_isolated_pawns(ctx_after, opp)

    my_before_files = {chess.square_file(sq) for sq in my_before}
    new_my_iso = [sq for sq in my_after if chess.square_file(sq) not in my_before_files]
    if new_my_iso:
        p_type = my_after[new_my_iso[0]]
        impact = ImbalanceImpact.NEGATIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
        details: dict[str, str] = {"squares": format_squares(new_my_iso)}
        if len(new_my_iso) == 1:
            details["pawn_type"] = p_type
        notes.append(note("created_isolated_pawn", impact, details))

    opp_before_files = {chess.square_file(sq) for sq in opp_before}
    new_opp_iso = [sq for sq in opp_after if chess.square_file(sq) not in opp_before_files]
    if new_opp_iso:
        p_type = opp_after[new_opp_iso[0]]
        impact = ImbalanceImpact.POSITIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
        details_opp: dict[str, str] = {"squares": format_squares(new_opp_iso)}
        if len(new_opp_iso) == 1:
            details_opp["pawn_type"] = p_type
        notes.append(note("isolated_opp_pawn", impact, details_opp))

    new_knights = moved_piece_squares(ctx_before.board, ctx_after.board, chess.KNIGHT, mover)
    if new_knights and my_after:
        supported_squares: set[chess.Square] = set()
        for iso_sq in my_after:
            if chess.square_file(iso_sq) in CENTRAL_FILES:
                supported_squares.update(pawn_capture_squares(iso_sq, mover))
        for k_sq in sorted(new_knights):
            if k_sq in supported_squares and relative_rank(k_sq, mover) >= 3:
                notes.append(
                    note(
                        "isolated_pawn_outpost",
                        ImbalanceImpact.POSITIVE,
                        {"square": chess.square_name(k_sq)},
                    )
                )

    my_after_by_file = {chess.square_file(sq): sq for sq in my_after}
    for iso_before in sorted(my_before):
        f = chess.square_file(iso_before)
        if f in my_after_by_file:
            iso_after = my_after_by_file[f]
            if (
                iso_after != iso_before
                and relative_rank(iso_after, mover) > relative_rank(iso_before, mover)
                and relative_rank(iso_after, mover) >= 4
            ):
                notes.append(
                    note(
                        "isolated_pawn_break",
                        ImbalanceImpact.POSITIVE,
                        {"square": chess.square_name(iso_after)},
                    )
                )
        elif ctx_after.side(mover).pawn_count_on_file(f) == 0:
            opp_pawns_before = len(ctx_before.board.pieces(chess.PAWN, opp))
            opp_pawns_after = len(ctx_after.board.pieces(chess.PAWN, opp))
            if opp_pawns_after < opp_pawns_before:
                notes.append(
                    note(
                        "isolated_pawn_traded",
                        ImbalanceImpact.POSITIVE,
                        {"square": chess.square_name(iso_before)},
                    )
                )

    my_rooks_before = len(ctx_before.board.pieces(chess.ROOK, mover))
    my_rooks_after = len(ctx_after.board.pieces(chess.ROOK, mover))
    opp_rooks_before = len(ctx_before.board.pieces(chess.ROOK, opp))
    opp_rooks_after = len(ctx_after.board.pieces(chess.ROOK, opp))
    if my_after and my_rooks_after < my_rooks_before and opp_rooks_after < opp_rooks_before:
        for iso_sq in sorted(my_after):
            if chess.square_file(iso_sq) in CENTRAL_FILES:
                notes.append(
                    note(
                        "isolated_pawn_rook_trade",
                        ImbalanceImpact.POSITIVE,
                        {"pawn": chess.square_name(iso_sq)},
                    )
                )
                break

    opp_step = pawn_step(opp)
    my_minors_before = minor_count(ctx_before.board, mover)
    my_minors_after = minor_count(ctx_after.board, mover)
    opp_minors_before = minor_count(ctx_before.board, opp)
    opp_minors_after = minor_count(ctx_after.board, opp)
    minor_traded = my_minors_after < my_minors_before and opp_minors_after < opp_minors_before
    minor_trade_offered = _offered_last_minor_trade(ctx_before, ctx_after, mover)

    for opp_iso in sorted(opp_after):
        if opp_iso not in opp_before:
            continue
        stop_sq = opp_iso + opp_step
        if 0 <= stop_sq < 64:
            p_before = ctx_before.board.piece_at(stop_sq)
            p_after = ctx_after.board.piece_at(stop_sq)
            was_blockaded = p_before is not None and p_before.color == mover
            now_blockaded = p_after is not None and p_after.color == mover
            if now_blockaded and not was_blockaded:
                notes.append(
                    note(
                        "isolated_pawn_blockaded",
                        ImbalanceImpact.POSITIVE,
                        {
                            "square": chess.square_name(stop_sq),
                            "pawn": chess.square_name(opp_iso),
                        },
                    )
                )

        if (
            opp_iso in ctx_after.side(mover).pawn_attacks
            and opp_iso not in ctx_before.side(mover).pawn_attacks
        ):
            notes.append(
                note(
                    "isolated_pawn_undermined",
                    ImbalanceImpact.POSITIVE,
                    {"pawn": chess.square_name(opp_iso)},
                )
            )

        if chess.square_file(opp_iso) in CENTRAL_FILES and (
            (minor_traded and opp_minors_after <= 1) or minor_trade_offered
        ):
            notes.append(
                note(
                    "isolated_pawn_minor_trade",
                    ImbalanceImpact.POSITIVE,
                    {"pawn": chess.square_name(opp_iso)},
                )
            )

    return notes
