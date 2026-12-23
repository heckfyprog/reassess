import chess

from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)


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
    board_before: chess.Board,
    board_after: chess.Board,
) -> list[ImbalanceNote]:
    notes: list[ImbalanceNote] = []
    pass
    return notes
