from enum import StrEnum

from reassess.engines.models import MoveClass, StockfishLayer
from reassess.engines.stockfish import cp_to_win_percent
from reassess.games import Ply
from reassess.strategy.models import ImbalanceImpact, StrategyLayer
from reassess.tactics.models import TacticalCategory, TacticalImpact, TacticalLayer

SKIP_CLASSES = frozenset({MoveClass.BOOK, MoveClass.FORCED})
SEVERE_ERRORS = frozenset({MoveClass.MISTAKE, MoveClass.BLUNDER})


class MoveBadge(StrEnum):
    BRILLIANT = "brilliant"
    GREAT = "great"
    TACTICAL = "tactical"
    POSITIONAL = "positional"
    RESOURCE = "resource"
    MISS = "miss"


def _mover_win(eval_cp: int, is_white: bool) -> float:
    win_white = cp_to_win_percent(eval_cp)
    return win_white if is_white else 100.0 - win_white


def _has_tactical_strike(tactics: TacticalLayer | None) -> bool:
    if tactics is None:
        return False
    return any(
        n.category == TacticalCategory.MOTIF and n.impact == TacticalImpact.POSITIVE
        for n in tactics.notes
    )


def _faced_pressure(prev_ply: Ply | None, prev_tactics: TacticalLayer | None) -> bool:
    if prev_ply is not None and "+" in prev_ply.san:
        return True
    if prev_tactics is None:
        return False
    return any(
        n.impact == TacticalImpact.POSITIVE
        and n.category in (TacticalCategory.MOTIF, TacticalCategory.THREAT)
        for n in prev_tactics.notes
    )


def detect_badges(
    ply: Ply,
    classification: MoveClass,
    practical_loss: float,
    sf: StockfishLayer | None,
    tactics: TacticalLayer | None,
    strategy: StrategyLayer | None,
    *,
    prev_ply: Ply | None = None,
    prev_classification: MoveClass | None = None,
    prev_sf: StockfishLayer | None = None,
    prev_tactics: TacticalLayer | None = None,
) -> tuple[MoveBadge, ...]:
    if sf is None or classification in SKIP_CLASSES:
        return ()

    badges: list[MoveBadge] = []
    win_before = _mover_win(sf.eval_before, ply.is_white)
    win_after = _mover_win(sf.eval_after, ply.is_white)

    prev_win_before = _mover_win(prev_sf.eval_before, ply.is_white) if prev_sf is not None else None
    if (
        classification in SEVERE_ERRORS
        and prev_classification in SEVERE_ERRORS
        and win_after >= 40.0
        and (prev_win_before is None or win_after >= prev_win_before - 10.0)
    ):
        badges.append(MoveBadge.MISS)
        return tuple(badges)

    if classification != MoveClass.GOOD:
        return ()

    is_tactical = practical_loss < 1.0 and _has_tactical_strike(tactics)
    if is_tactical:
        badges.append(MoveBadge.TACTICAL)

    if (
        practical_loss < 1.0
        and sf.win_loss <= 1.5
        and 10.0 <= win_before <= 40.0
        and win_after >= 12.0
        and _faced_pressure(prev_ply, prev_tactics)
    ):
        badges.append(MoveBadge.RESOURCE)

    if (
        not is_tactical
        and practical_loss < 1.5
        and 15.0 <= win_before <= 85.0
        and strategy is not None
        and any(n.impact == ImbalanceImpact.POSITIVE for n in strategy.notes)
        and not any(n.impact == ImbalanceImpact.NEGATIVE for n in strategy.notes)
    ):
        badges.append(MoveBadge.POSITIONAL)

    return tuple(badges)
