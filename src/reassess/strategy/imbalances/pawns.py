from dataclasses import dataclass

import chess

from reassess.strategy.context import BoardContext, relative_rank
from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)


@dataclass(frozen=True, slots=True)
class PawnSnapshot:
    isolated: frozenset[chess.Square]
    doubled: frozenset[chess.Square]
    backward: frozenset[chess.Square]
    passed: frozenset[chess.Square]

    islands: int


def _is_isolated(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    f = chess.square_file(square)
    side = ctx.side(color)
    return side.pawn_count_on_file(f - 1) == 0 and side.pawn_count_on_file(f + 1) == 0


def _is_doubled(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    f = chess.square_file(square)
    return ctx.side(color).pawn_count_on_file(f) >= 2


def _is_passed(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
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


def _is_backward(ctx: BoardContext, square: chess.Square, color: chess.Color) -> bool:
    if _is_isolated(ctx, square, color):
        return False
    step = 8 if color == chess.WHITE else -8
    stop_sq = square + step
    if not 0 <= stop_sq < 64:
        return False
    side = ctx.side(color)
    opp = ctx.opponent(color)
    return not side.can_pawn_control(stop_sq) and stop_sq in opp.pawn_attacks


def _analyze_pawns(
    ctx: BoardContext,
    color: chess.Color,
) -> PawnSnapshot:
    isolated_pawns: set[chess.Square] = set()
    doubled_pawns: set[chess.Square] = set()
    backward_pawns: set[chess.Square] = set()
    passed_pawns: set[chess.Square] = set()
    islands = 0

    side = ctx.side(color)

    in_island = False

    for f, pawns in enumerate(side.pawns_by_file):
        if not pawns:
            in_island = False
            continue
        front = pawns[-1]

        if not in_island:
            islands += 1
            in_island = True
        if len(pawns) >= 2:
            doubled_pawns.update(pawns)
        if side.pawn_count_on_file(f - 1) == 0 and side.pawn_count_on_file(f + 1) == 0:
            isolated_pawns.update(pawns)
        if _is_passed(ctx, front, color):
            passed_pawns.add(front)
        for sq in pawns:
            if _is_backward(ctx, sq, color):
                backward_pawns.add(sq)

    return PawnSnapshot(
        isolated=frozenset(isolated_pawns),
        doubled=frozenset(doubled_pawns),
        backward=frozenset(backward_pawns),
        passed=frozenset(passed_pawns),
        islands=islands,
    )


@dataclass(frozen=True, slots=True)
class PawnStructure:
    type: str


def _analyze_structures(
    ctx_before: BoardContext, ctx_after: BoardContext, color: chess.Color
) -> str:
    structures = "text"
    return structures


def _format_squares(squares: frozenset[chess.Square]) -> str:
    return ", ".join(chess.square_name(sq) for sq in sorted(squares))


def _diff_own_pawns(
    before: PawnSnapshot,
    after: PawnSnapshot,
) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []

    if len(after.passed) > len(before.passed):
        notes.append(
            _note(
                "created_passed_pawn",
                ImbalanceImpact.POSITIVE,
                {"squares": _format_squares(after.passed - before.passed)},
            )
        )

    if len(after.doubled) > len(before.doubled):
        notes.append(
            _note(
                "doubled_own_pawns",
                ImbalanceImpact.NEGATIVE,
                {"squares": _format_squares(after.doubled - before.doubled)},
            )
        )
    elif len(after.doubled) < len(before.doubled):
        notes.append(_note("undoubled_own_pawns", ImbalanceImpact.POSITIVE))

    if len(after.isolated) > len(before.isolated):
        notes.append(
            _note(
                "created_isolated_pawn",
                ImbalanceImpact.NEGATIVE,
                {"squares": _format_squares(after.isolated - before.isolated)},
            )
        )

    if len(after.backward) > len(before.backward):
        notes.append(
            _note(
                "created_backward_pawn",
                ImbalanceImpact.NEGATIVE,
                {"squares": _format_squares(after.backward - before.backward)},
            )
        )

    if after.islands > before.islands:
        notes.append(
            _note(
                "damaged_own_structure",
                ImbalanceImpact.NEGATIVE,
                {"islands_before": before.islands, "islands_after": after.islands},
            )
        )

    return notes


def _diff_opp_pawns(
    before: PawnSnapshot,
    after: PawnSnapshot,
) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []

    if len(after.passed) > len(before.passed):
        notes.append(
            _note(
                "allowed_passed_pawn",
                ImbalanceImpact.NEGATIVE,
                {"squares": _format_squares(after.passed - before.passed)},
            )
        )

    if len(after.doubled) > len(before.doubled):
        notes.append(
            _note(
                "doubled_opp_pawns",
                ImbalanceImpact.POSITIVE,
                {"squares": _format_squares(after.doubled - before.doubled)},
            )
        )

    if len(after.isolated) > len(before.isolated):
        notes.append(
            _note(
                "isolated_opp_pawn",
                ImbalanceImpact.POSITIVE,
                {"squares": _format_squares(after.isolated - before.isolated)},
            )
        )

    if len(after.backward) > len(before.backward):
        notes.append(
            _note(
                "created_opp_backward_pawn",
                ImbalanceImpact.POSITIVE,
                {"squares": _format_squares(after.backward - before.backward)},
            )
        )

    if after.islands > before.islands:
        notes.append(
            _note(
                "damaged_opp_structure",
                ImbalanceImpact.POSITIVE,
                {"islands_before": before.islands, "islands_after": after.islands},
            )
        )

    return notes


def _note(
    code: str,
    impact: ImbalanceImpact,
    details: dict[str, ImbalanceDetailValue] | None = None,
) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.PAWN_STRUCTURE,
        code=code,
        impact=impact,
        details=details,
    )


def analyze_pawn_structures(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover

    my_before = _analyze_pawns(ctx_before, mover)
    my_after = _analyze_pawns(ctx_after, mover)
    opp_before = _analyze_pawns(ctx_before, opp)
    opp_after = _analyze_pawns(ctx_after, opp)

    return [
        *_diff_own_pawns(my_before, my_after),
        *_diff_opp_pawns(opp_before, opp_after),
    ]
