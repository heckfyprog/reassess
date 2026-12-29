from reassess.strategy.context import BoardContext
from reassess.strategy.imbalances.minor_pieces.bishops import analyze_bishops
from reassess.strategy.imbalances.minor_pieces.knights import analyze_knights
from reassess.strategy.imbalances.minor_pieces.trades import analyze_minor_trades
from reassess.strategy.models import ImbalanceNote


def analyze_minor_pieces(
    before: BoardContext,
    after: BoardContext,
) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []

    notes.extend(analyze_bishops(before, after))
    notes.extend(analyze_knights(before, after))
    notes.extend(analyze_minor_trades(before, after))

    return notes


__all__ = ["analyze_minor_pieces"]
