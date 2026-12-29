from dataclasses import dataclass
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
from reassess.strategy.imbalances.minor_pieces._common import note
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote

_HOME_BISHOP_SQUARES: dict[chess.Color, frozenset[chess.Square]] = {
    chess.WHITE: frozenset((chess.C1, chess.F1)),
    chess.BLACK: frozenset((chess.C8, chess.F8)),
}
BishopType = Literal["good", "bad", "active"]
BishopColor = SquareColor
STRONG_BISHOPS: tuple[BishopType, ...] = ("good", "active")


@dataclass(frozen=True, slots=True)
class _BishopStats:
    square: chess.Square
    color: chess.Color
    b_type: BishopType
    same_color_pawns: int
    safe_moves: int

    @property
    def on_home_square(self) -> bool:
        return self.square in _HOME_BISHOP_SQUARES[self.color]


def _same_color_pawn_weights(ctx: BoardContext, color: chess.Color) -> dict[BishopColor, int]:
    light_pawns = 0
    dark_pawns = 0
    for file_idx, pawns in enumerate(ctx.side(color).pawns_by_file):
        weight = 2 if file_idx in CORE_CENTER_FILES else 1
        for pawn in pawns:
            if is_light_square(pawn):
                light_pawns += weight
            else:
                dark_pawns += weight
    return {"light": light_pawns, "dark": dark_pawns}


def _safe_bishop_moves(ctx: BoardContext, bishop: chess.Square, color: chess.Color) -> int:
    board = ctx.board
    opp = ctx.opponent(color)
    attacks = board.attacks(bishop)
    return len(attacks & ~board.occupied_co[color] & ~opp.pawn_attacks)


def _bishop_stats(ctx: BoardContext, color: chess.Color) -> dict[BishopColor, _BishopStats]:
    pawn_weights = _same_color_pawn_weights(ctx, color)
    types = classify_bishops(ctx, color)
    result: dict[BishopColor, _BishopStats] = {}

    for bishop in ctx.board.pieces(chess.BISHOP, color):
        b_color = square_color(bishop)
        stats = _BishopStats(
            square=bishop,
            color=color,
            b_type=types[b_color],
            same_color_pawns=pawn_weights[b_color],
            safe_moves=_safe_bishop_moves(ctx, bishop, color),
        )
        if b_color not in result or stats.b_type == "bad":
            result[b_color] = stats

    return result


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

    board_before = ctx_before.board
    mover = board_before.turn
    opponent = not mover

    my_b_before = classify_bishops(ctx_before, mover)
    my_b_after = classify_bishops(ctx_after, mover)
    opp_b_before = classify_bishops(ctx_before, opponent)
    opp_b_after = classify_bishops(ctx_after, opponent)

    if len(my_b_before) < 2 and len(my_b_after) == 2:
        notes.append(note("bishop_pair_gained", ImbalanceImpact.POSITIVE))
    elif len(my_b_before) == 2 and len(my_b_after) < 2 and len(opp_b_after) == 2:
        notes.append(note("bishop_pair_lost", ImbalanceImpact.NEGATIVE))
    elif len(opp_b_before) == 2 and len(opp_b_after) < 2 and len(my_b_after) == 2:
        notes.append(note("won_bishop_pair", ImbalanceImpact.POSITIVE))

    my_stats_before = _bishop_stats(ctx_before, mover)
    my_stats_after = _bishop_stats(ctx_after, mover)
    opp_stats_before = _bishop_stats(ctx_before, opponent)
    opp_stats_after = _bishop_stats(ctx_after, opponent)

    for b_color, after_s in my_stats_after.items():
        before_s = my_stats_before.get(b_color)
        if before_s is None:
            continue

        improved_tier = before_s.b_type == "bad" and after_s.b_type in STRONG_BISHOPS
        big_mobility_gain = (after_s.safe_moves - before_s.safe_moves) >= 3
        freed_by_pawns = (
            before_s.b_type == "bad"
            and after_s.same_color_pawns < before_s.same_color_pawns
            and after_s.safe_moves >= 4
            and (after_s.safe_moves - before_s.safe_moves) >= 2
        )

        worsened_tier = before_s.b_type in STRONG_BISHOPS and after_s.b_type == "bad"
        more_entombed = (
            after_s.b_type == "bad"
            and after_s.same_color_pawns > before_s.same_color_pawns
            and (after_s.safe_moves < before_s.safe_moves or not after_s.on_home_square)
        )
        big_mobility_drop = (
            after_s.b_type == "bad" and (before_s.safe_moves - after_s.safe_moves) >= 3
        )

        details = {
            "bishop": f"{b_color}_bishop",
            "before": before_s.b_type,
            "after": after_s.b_type,
        }
        if improved_tier or big_mobility_gain or freed_by_pawns:
            notes.append(note("bishop_activated", ImbalanceImpact.POSITIVE, details))
        elif worsened_tier or more_entombed or big_mobility_drop:
            notes.append(note("worsened_own_bishop", ImbalanceImpact.NEGATIVE, details))

    for b_color, after_s in opp_stats_after.items():
        before_s = opp_stats_before.get(b_color)
        if before_s is None:
            continue

        worsened_tier = before_s.b_type in STRONG_BISHOPS and after_s.b_type == "bad"
        restricted_bad = after_s.b_type == "bad" and (before_s.safe_moves - after_s.safe_moves) >= 2
        if worsened_tier or restricted_bad:
            notes.append(
                note(
                    "worsened_opp_bishop",
                    ImbalanceImpact.POSITIVE,
                    {
                        "bishop": f"{b_color}_bishop",
                        "before": before_s.b_type,
                        "after": after_s.b_type,
                    },
                )
            )

    return notes
