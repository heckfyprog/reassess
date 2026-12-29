from collections.abc import Mapping

from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)


def note(
    code: str,
    impact: ImbalanceImpact,
    details: Mapping[str, ImbalanceDetailValue] | None = None,
) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.MINOR_PIECES,
        code=code,
        impact=impact,
        details=dict(details) if details is not None else None,
    )
