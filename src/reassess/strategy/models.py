from dataclasses import dataclass
from enum import StrEnum


class ImbalanceImpact(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class ImbalanceCategory(StrEnum):
    MINOR_PIECES = "minor_pieces"
    PAWN_STRUCTURE = "pawn_structure"
    SPACE = "space"
    FILES_SQUARES = "file_squares"
    KING_SAFETY = "king_safety"
    DEVELOPMENT = "development"
    INITIATIVE = "initiative"


ImbalanceDetailValue = int | str | bool


@dataclass(frozen=True, slots=True)
class ImbalanceNote:
    category: ImbalanceCategory
    code: str
    impact: ImbalanceImpact
    details: dict[str, ImbalanceDetailValue] | None = None


@dataclass(frozen=True, slots=True)
class StrategyLayer:
    ply_number: int
    notes: tuple[ImbalanceNote, ...] = ()
