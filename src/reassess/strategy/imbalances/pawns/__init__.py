from reassess.strategy.context import BoardContext
from reassess.strategy.imbalances.pawns.backward import (
    BackwardPawnType,
    analyze_backward_pawns,
    classify_backward_pawns,
)
from reassess.strategy.imbalances.pawns.doubled import (
    DoubledPawnType,
    analyze_doubled_pawns,
    classify_doubled_pawns,
)
from reassess.strategy.imbalances.pawns.islands import analyze_islands
from reassess.strategy.imbalances.pawns.isolated import (
    IsolatedPawnType,
    analyze_isolated_pawns,
    classify_isolated_pawns,
)
from reassess.strategy.imbalances.pawns.passed import (
    PassedPawnType,
    analyze_passed_pawns,
    classify_passed_pawns,
)
from reassess.strategy.models import ImbalanceNote


def analyze_pawn_structures(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover

    notes: list[ImbalanceNote] = []
    notes.extend(analyze_doubled_pawns(ctx_before, ctx_after))
    notes.extend(analyze_isolated_pawns(ctx_before, ctx_after))
    notes.extend(analyze_backward_pawns(ctx_before, ctx_after))
    notes.extend(analyze_passed_pawns(ctx_before, ctx_after))
    notes.extend(
        analyze_islands(
            ctx_before,
            ctx_after,
            my_doubled_before=classify_doubled_pawns(ctx_before, mover),
            my_doubled_after=classify_doubled_pawns(ctx_after, mover),
            my_iso_before=classify_isolated_pawns(ctx_before, mover),
            my_iso_after=classify_isolated_pawns(ctx_after, mover),
            my_bw_before=classify_backward_pawns(ctx_before, mover),
            my_bw_after=classify_backward_pawns(ctx_after, mover),
            opp_doubled_before=classify_doubled_pawns(ctx_before, opp),
            opp_doubled_after=classify_doubled_pawns(ctx_after, opp),
            opp_iso_before=classify_isolated_pawns(ctx_before, opp),
            opp_iso_after=classify_isolated_pawns(ctx_after, opp),
            opp_bw_before=classify_backward_pawns(ctx_before, opp),
            opp_bw_after=classify_backward_pawns(ctx_after, opp),
        )
    )
    return notes


__all__ = [
    "BackwardPawnType",
    "DoubledPawnType",
    "IsolatedPawnType",
    "PassedPawnType",
    "analyze_pawn_structures",
    "classify_backward_pawns",
    "classify_doubled_pawns",
    "classify_isolated_pawns",
    "classify_passed_pawns",
]
