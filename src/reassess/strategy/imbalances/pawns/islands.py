import chess

from reassess.strategy.context import BoardContext
from reassess.strategy.imbalances.pawns._common import note
from reassess.strategy.imbalances.pawns.backward import BackwardPawnType
from reassess.strategy.imbalances.pawns.doubled import DoubledPawnType
from reassess.strategy.imbalances.pawns.isolated import IsolatedPawnType
from reassess.strategy.models import ImbalanceImpact, ImbalanceNote


def count_islands(ctx: BoardContext, color: chess.Color) -> int:
    islands = 0
    in_island = False
    for pawns in ctx.side(color).pawns_by_file:
        if pawns:
            if not in_island:
                islands += 1
                in_island = True
        else:
            in_island = False
    return islands


def _is_compensated_split(
    doubled_before: dict[str, DoubledPawnType],
    doubled_after: dict[str, DoubledPawnType],
    isolated_before: dict[chess.Square, IsolatedPawnType],
    isolated_after: dict[chess.Square, IsolatedPawnType],
    backward_before: dict[chess.Square, BackwardPawnType],
    backward_after: dict[chess.Square, BackwardPawnType],
    island_delta: int,
) -> bool:
    if island_delta != 1:
        return False

    new_doubled = [v for k, v in doubled_after.items() if k not in doubled_before]
    if new_doubled and all(t in ("beneficial", "compensated") for t in new_doubled):
        return True

    before_iso_files = {chess.square_file(sq) for sq in isolated_before}
    new_iso = [
        v for sq, v in isolated_after.items() if chess.square_file(sq) not in before_iso_files
    ]
    if new_iso and all(t in ("dynamic", "compensated") for t in new_iso):
        return True

    new_bw = [v for sq, v in backward_after.items() if sq not in backward_before]
    return bool(new_bw) and all(t == "temporary" for t in new_bw)


def analyze_islands(
    ctx_before: BoardContext,
    ctx_after: BoardContext,
    *,
    my_doubled_before: dict[str, DoubledPawnType],
    my_doubled_after: dict[str, DoubledPawnType],
    my_iso_before: dict[chess.Square, IsolatedPawnType],
    my_iso_after: dict[chess.Square, IsolatedPawnType],
    my_bw_before: dict[chess.Square, BackwardPawnType],
    my_bw_after: dict[chess.Square, BackwardPawnType],
    opp_doubled_before: dict[str, DoubledPawnType],
    opp_doubled_after: dict[str, DoubledPawnType],
    opp_iso_before: dict[chess.Square, IsolatedPawnType],
    opp_iso_after: dict[chess.Square, IsolatedPawnType],
    opp_bw_before: dict[chess.Square, BackwardPawnType],
    opp_bw_after: dict[chess.Square, BackwardPawnType],
) -> list[ImbalanceNote]:
    mover = ctx_before.board.turn
    opp = not mover
    notes: list[ImbalanceNote] = []

    my_before_cnt = count_islands(ctx_before, mover)
    my_after_cnt = count_islands(ctx_after, mover)
    if my_after_cnt > my_before_cnt and not _is_compensated_split(
        my_doubled_before,
        my_doubled_after,
        my_iso_before,
        my_iso_after,
        my_bw_before,
        my_bw_after,
        my_after_cnt - my_before_cnt,
    ):
        notes.append(
            note(
                "damaged_own_structure",
                ImbalanceImpact.NEGATIVE,
                {"islands_before": my_before_cnt, "islands_after": my_after_cnt},
            )
        )

    opp_before_cnt = count_islands(ctx_before, opp)
    opp_after_cnt = count_islands(ctx_after, opp)
    if opp_after_cnt > opp_before_cnt and not _is_compensated_split(
        opp_doubled_before,
        opp_doubled_after,
        opp_iso_before,
        opp_iso_after,
        opp_bw_before,
        opp_bw_after,
        opp_after_cnt - opp_before_cnt,
    ):
        notes.append(
            note(
                "damaged_opp_structure",
                ImbalanceImpact.POSITIVE,
                {"islands_before": opp_before_cnt, "islands_after": opp_after_cnt},
            )
        )

    return notes
