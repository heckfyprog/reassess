from typing import Literal

import chess

from reassess.strategy.context import BoardContext
from reassess.strategy.imbalances.pawns._common import (
    CENTRAL_FILES,
    format_squares,
    is_light_square,
    moved_piece_squares,
    note,
    pawn_capture_squares,
    pawn_step,
)
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote

DoubledPawnType = Literal["beneficial", "compensated", "weak"]


def _opp_bishop_can_target(
    ctx: BoardContext,
    target: chess.Square,
    color: chess.Color,
) -> bool:
    board = ctx.board
    side = ctx.side(color)
    opp = not color
    target_light = is_light_square(target)
    target_file = chess.square_file(target)
    target_rank = chess.square_rank(target)

    for b_sq in board.pieces(chess.BISHOP, opp):
        if is_light_square(b_sq) != target_light:
            continue
        attacks = board.attacks(b_sq)
        if target in attacks:
            return True
        for dst in attacks:
            if board.piece_at(dst) is not None or dst in side.pawn_attacks:
                continue
            df = abs(chess.square_file(dst) - target_file)
            dr = abs(chess.square_rank(dst) - target_rank)
            if df == dr and df > 0 and not (chess.SquareSet.between(dst, target) & board.occupied):
                return True
    return False


def _has_rook_on_adjacent_open_file(
    ctx: BoardContext,
    file_idx: int,
    color: chess.Color,
) -> bool:
    side = ctx.side(color)
    rooks = ctx.board.pieces(chess.ROOK, color)
    for adj in (file_idx - 1, file_idx + 1):
        if not 0 <= adj <= 7 or side.pawn_count_on_file(adj) > 0:
            continue
        if any(chess.square_file(r_sq) == adj for r_sq in rooks):
            return True
    return False


def classify_doubled_pawns(
    ctx: BoardContext,
    color: chess.Color,
) -> dict[str, DoubledPawnType]:
    side = ctx.side(color)
    opp = ctx.opponent(color)
    board = ctx.board
    step = pawn_step(color)
    result: dict[str, DoubledPawnType] = {}

    for f, pawns in enumerate(side.pawns_by_file):
        if len(pawns) < 2:
            continue

        file_name = chess.FILE_NAMES[f]
        front = pawns[-1]
        is_isolated = side.pawn_count_on_file(f - 1) == 0 and side.pawn_count_on_file(f + 1) == 0

        stop_sq = front + step
        blocker = board.piece_at(stop_sq) if 0 <= stop_sq < 64 else None
        blocked_by_enemy_pawn = blocker is not None and (
            blocker.color == opp.color and blocker.piece_type == chess.PAWN
        )
        can_capture_out = any(
            (p := board.piece_at(cap_sq)) is not None
            and p.color == opp.color
            and p.piece_type == chess.PAWN
            for cap_sq in pawn_capture_squares(front, color)
        )
        is_fixed = blocked_by_enemy_pawn and not can_capture_out
        front_defended = front in side.pawn_attacks

        undefended_attacked = any(
            sq not in side.pawn_attacks and opp.attack_counts[sq] > 0 for sq in pawns
        )
        has_open_adj_file = any(
            0 <= adj <= 7 and side.pawn_count_on_file(adj) == 0 for adj in (f - 1, f + 1)
        )

        p_type: DoubledPawnType
        if (
            is_fixed
            and not front_defended
            and (
                ctx.center == "closed"
                or undefended_attacked
                or _opp_bishop_can_target(ctx, front, color)
            )
            or (
                is_isolated
                and undefended_attacked
                and not _has_rook_on_adjacent_open_file(ctx, f, color)
            )
        ):
            p_type = "weak"
        elif (
            not is_isolated
            and (has_open_adj_file or f in CENTRAL_FILES)
            and not (is_fixed and not front_defended)
        ):
            p_type = "beneficial"
        else:
            p_type = "compensated"

        result[file_name] = p_type

    return result


def analyze_doubled_pawns(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover
    notes: list[ImbalanceNote] = []

    my_before = classify_doubled_pawns(ctx_before, mover)
    my_after = classify_doubled_pawns(ctx_after, mover)
    opp_before = classify_doubled_pawns(ctx_before, opp)
    opp_after = classify_doubled_pawns(ctx_after, opp)

    for f_name, p_type in my_after.items():
        if f_name not in my_before:
            f_idx = chess.FILE_NAMES.index(f_name)
            pawns = ctx_after.side(mover).pawns_on_file(f_idx)
            impact = ImbalanceImpact.NEGATIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
            notes.append(
                note(
                    "doubled_own_pawns",
                    impact,
                    {
                        "file": f_name,
                        "squares": format_squares(pawns),
                        "pawn_type": p_type,
                    },
                )
            )

    for f_name in my_before:
        if f_name not in my_after:
            notes.append(
                note(
                    "doubled_pawns_undoubled",
                    ImbalanceImpact.POSITIVE,
                    {"file": f_name},
                )
            )

    for f_name, p_type in opp_after.items():
        if f_name not in opp_before:
            f_idx = chess.FILE_NAMES.index(f_name)
            pawns = ctx_after.side(opp).pawns_on_file(f_idx)
            impact = ImbalanceImpact.POSITIVE if p_type == "weak" else ImbalanceImpact.NEUTRAL
            notes.append(
                note(
                    "doubled_opp_pawns",
                    impact,
                    {
                        "file": f_name,
                        "squares": format_squares(pawns),
                        "pawn_type": p_type,
                    },
                )
            )

    new_rooks = moved_piece_squares(ctx_before.board, ctx_after.board, chess.ROOK, mover)
    if new_rooks and my_after:
        before_rook_files = {
            chess.square_file(sq) for sq in ctx_before.board.pieces(chess.ROOK, mover)
        }
        my_side_after = ctx_after.side(mover)
        used_files: set[int] = set()
        for r_sq in new_rooks:
            rf = chess.square_file(r_sq)
            if rf in before_rook_files or my_side_after.pawn_count_on_file(rf) > 0:
                continue
            for df in (-1, 1):
                adj = rf + df
                if 0 <= adj <= 7 and chess.FILE_NAMES[adj] in my_after:
                    used_files.add(rf)
                    break
        for rf in sorted(used_files):
            notes.append(
                note(
                    "doubled_pawn_file_used",
                    ImbalanceImpact.POSITIVE,
                    {"file": chess.FILE_NAMES[rf]},
                )
            )

    opp_step = pawn_step(opp)
    my_side_before = ctx_before.side(mover)
    my_side_after = ctx_after.side(mover)

    for f_name, p_type in opp_after.items():
        if f_name not in opp_before:
            continue
        f_idx = chess.FILE_NAMES.index(f_name)
        pawns_after = ctx_after.side(opp).pawns_on_file(f_idx)
        if len(pawns_after) < 2:
            continue
        front = pawns_after[-1]
        stop_sq = front + opp_step
        if 0 <= stop_sq < 64:
            p_before = ctx_before.board.piece_at(stop_sq)
            p_after = ctx_after.board.piece_at(stop_sq)
            was_fixed_by_my_pawn = (
                p_before is not None
                and p_before.color == mover
                and p_before.piece_type == chess.PAWN
            )
            now_fixed_by_my_pawn = p_after is not None and (
                p_after.color == mover and p_after.piece_type == chess.PAWN
            )
            if now_fixed_by_my_pawn and not was_fixed_by_my_pawn:
                notes.append(
                    note(
                        "doubled_pawn_fixed",
                        ImbalanceImpact.POSITIVE,
                        {"file": f_name},
                    )
                )

        if p_type == "beneficial":
            continue
        opp_side_after = ctx_after.side(opp)
        for sq in reversed(pawns_after):
            if sq in opp_side_after.pawn_attacks:
                continue
            if my_side_after.attack_counts[sq] > my_side_before.attack_counts[sq]:
                notes.append(
                    note(
                        "doubled_pawn_targeted",
                        ImbalanceImpact.POSITIVE,
                        {"square": chess.square_name(sq)},
                    )
                )
                break

    return notes
