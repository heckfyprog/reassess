from dataclasses import dataclass
from typing import Literal

import chess

from reassess.strategy.context import EXTENDED_CENTER_FILES, BoardContext, relative_rank
from reassess.strategy.imbalances.minor_pieces._common import note
from reassess.strategy.models import ImbalanceDetailValue, ImbalanceImpact, ImbalanceNote

KnightType = Literal["passive", "active", "superior", "winning"]
STRONG_KNIGHTS: tuple[KnightType, ...] = ("active", "superior", "winning")
_RANK: dict[KnightType, int] = {"passive": 0, "active": 1, "superior": 2, "winning": 3}
_POS, _NEG = ImbalanceImpact.POSITIVE, ImbalanceImpact.NEGATIVE


@dataclass(frozen=True, slots=True)
class _Knight:
    sq: chess.Square
    k_type: KnightType
    rel_rank: int
    outpost: bool
    safe: bool
    safe_moves: int
    on_rim: bool
    in_center: bool
    blockaded: chess.Square | None
    attacked_by_pawn: bool


def _ev(
    code: str,
    impact: ImbalanceImpact,
    sq: chess.Square,
    origin: chess.Square | None = None,
    **extra: ImbalanceDetailValue,
) -> ImbalanceNote:
    details: dict[str, ImbalanceDetailValue] = {}
    if origin is not None:
        details["from"] = chess.square_name(origin)
    details["square"] = chess.square_name(sq)
    details.update(extra)
    return note(code, impact, details)


def is_knight_outpost(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    return ctx.is_outpost_square(square, color)


def _classify_one(
    ctx: BoardContext, sq: chess.Square, color: chess.Color, outpost: bool
) -> KnightType:
    r, on_rim = relative_rank(sq, color), chess.square_file(sq) in (0, 7)
    if r <= 2:
        return "passive"
    if r == 3:
        if outpost:
            return "superior"
        supported = (
            not on_rim
            and sq in ctx.side(color).pawn_attacks
            and sq not in ctx.opponent(color).pawn_attacks
        )
        return "active" if supported else "passive"
    if r == 4:
        return "superior" if outpost else "active"
    return "active" if on_rim else ("winning" if (outpost or r >= 6) else "superior")


def _blockaded_pawn(ctx: BoardContext, sq: chess.Square, color: chess.Color) -> chess.Square | None:
    if relative_rank(sq, color) == 7 or not ctx.is_safe_for_piece(sq, color):
        return None
    front = sq + 8 if color == chess.WHITE else sq - 8
    opp = not color
    piece = ctx.board.piece_at(front)
    if piece is None or piece.color != opp or piece.piece_type != chess.PAWN:
        return None
    f, r = chess.square_file(front), chess.square_rank(front)
    opp_side, own_side = ctx.side(opp), ctx.side(color)
    isolated = not opp_side.pawn_count_on_file(f - 1) and not opp_side.pawn_count_on_file(f + 1)
    passed = not any(
        (chess.square_rank(p) > r if opp == chess.WHITE else chess.square_rank(p) < r)
        for af in (f - 1, f, f + 1)
        for p in own_side.pawns_on_file(af)
    )
    return front if (passed or isolated) else None


def classify_knights(ctx: BoardContext, color: chess.Color) -> dict[chess.Square, KnightType]:
    return {
        sq: _classify_one(ctx, sq, color, is_knight_outpost(ctx, sq, color))
        for sq in ctx.board.pieces(chess.KNIGHT, color)
    }


def _knight_stats(ctx: BoardContext, color: chess.Color) -> dict[chess.Square, _Knight]:
    opp_pawns = ctx.opponent(color).pawn_attacks
    result: dict[chess.Square, _Knight] = {}
    for sq in ctx.board.pieces(chess.KNIGHT, color):
        r, f = relative_rank(sq, color), chess.square_file(sq)
        outpost = is_knight_outpost(ctx, sq, color)
        safe_moves = len(ctx.board.attacks(sq) & ~ctx.board.occupied_co[color] & ~opp_pawns)
        result[sq] = _Knight(
            sq,
            _classify_one(ctx, sq, color, outpost),
            r,
            outpost,
            ctx.is_safe_for_piece(sq, color),
            safe_moves,
            f in (0, 7),
            f in EXTENDED_CENTER_FILES and r in (3, 4),
            _blockaded_pawn(ctx, sq, color),
            sq in opp_pawns,
        )
    return result


def _eval_own(before: _Knight | None, after: _Knight) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []
    blockade = (
        _ev("knight_blockade", _POS, after.sq, pawn=chess.square_name(after.blockaded))
        if after.blockaded is not None and (before is None or after.blockaded != before.blockaded)
        else None
    )
    if before is None:
        if after.outpost:
            notes.append(_ev("knight_outpost", _POS, after.sq, knight_type=after.k_type))
        return [*notes, blockade] if blockade is not None else notes

    bt, at = before.k_type, after.k_type
    delta, move_gain = _RANK[at] - _RANK[bt], after.safe_moves - before.safe_moves

    if before.sq == after.sq:
        if not before.outpost and after.outpost:
            notes.append(_ev("knight_outpost_secured", _POS, after.sq, knight_type=at))
        elif before.outpost and not after.outpost:
            notes.append(_ev("lost_knight_outpost", _NEG, after.sq, knight_type=bt))
        elif bt == "active" and at == "passive":
            notes.append(_ev("knight_worsened", _NEG, after.sq, before=bt, after=at))
        elif after.safe_moves <= 1 and move_gain <= -2 and not after.outpost:
            notes.append(
                _ev(
                    "knight_worsened",
                    _NEG,
                    after.sq,
                    before=bt,
                    after=at,
                    safe_moves=after.safe_moves,
                )
            )
        return [*notes, blockade] if blockade is not None else notes

    if after.outpost:
        notes.append(_ev("knight_outpost", _POS, after.sq, knight_type=at))
    else:
        reason: str | None = None
        if after.in_center and not before.in_center and after.safe:
            reason = "centralized"
        elif before.on_rim and not after.on_rim and after.safe and move_gain >= 2:
            reason = "off_rim"
        if reason is not None or delta >= 2 or (delta == 1 and bt == "passive" and move_gain >= 2):
            extra: dict[str, ImbalanceDetailValue] = {"before": bt, "after": at}
            if reason is not None:
                extra["reason"] = reason
            notes.append(_ev("knight_improved", _POS, after.sq, before.sq, **extra))

    if blockade is not None:
        notes.append(blockade)

    if before.outpost and not after.outpost:
        notes.append(_ev("lost_knight_outpost", _NEG, after.sq, before.sq, knight_type=bt))
    elif (
        after.on_rim
        and not before.on_rim
        and not after.outpost
        and after.blockaded is None
        and (after.safe_moves <= 2 or delta < 0)
    ):
        notes.append(
            _ev("knight_sidelined", _NEG, after.sq, before.sq, safe_moves=after.safe_moves)
        )
    elif delta <= -2 or (before.rel_rank >= 4 and after.rel_rank <= 2):
        notes.append(_ev("knight_worsened", _NEG, after.sq, before.sq, before=bt, after=at))
    return notes


def _eval_opp(before: _Knight, after: _Knight) -> ImbalanceNote | None:
    if before.outpost and not after.outpost:
        return _ev("disrupted_opp_outpost", _POS, after.sq, knight_type=before.k_type)
    if after.outpost:
        return None
    if not before.attacked_by_pawn and after.attacked_by_pawn:
        return _ev("opp_knight_chased", _POS, after.sq)
    if _RANK[after.k_type] < _RANK[before.k_type]:
        return _ev("worsened_opp_knight", _POS, after.sq, before=before.k_type, after=after.k_type)
    if after.safe_moves <= 2 and before.safe_moves - after.safe_moves >= 2:
        return _ev("opp_knight_restricted", _POS, after.sq, safe_moves=after.safe_moves)
    return None


def analyze_knights(ctx_before: BoardContext, ctx_after: BoardContext) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    my_b, my_a = _knight_stats(ctx_before, mover), _knight_stats(ctx_after, mover)
    opp_b, opp_a = _knight_stats(ctx_before, not mover), _knight_stats(ctx_after, not mover)

    removed, added = sorted(set(my_b) - set(my_a)), sorted(set(my_a) - set(my_b))
    notes: list[ImbalanceNote] = []
    if len(removed) == 1 and len(added) == 1 and len(my_b) == len(my_a):
        notes.extend(_eval_own(my_b[removed[0]], my_a[added[0]]))
    else:
        for sq in added:
            notes.extend(_eval_own(None, my_a[sq]))
    for sq in sorted(set(my_b) & set(my_a)):
        notes.extend(_eval_own(my_b[sq], my_a[sq]))
    for sq in sorted(set(opp_b) & set(opp_a)):
        if (n := _eval_opp(opp_b[sq], opp_a[sq])) is not None:
            notes.append(n)
    return notes
