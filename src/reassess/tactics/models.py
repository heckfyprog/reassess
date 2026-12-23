from dataclasses import dataclass
from enum import StrEnum


class TacticalImpact(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class TacticalCategory(StrEnum):
    MATERIAL = "material"
    MOTIF = "motif"
    THREAT = "threat"


TacticalDetailValue = int | str | bool


@dataclass(frozen=True, slots=True)
class TacticalNote:
    category: TacticalCategory
    code: str
    impact: TacticalImpact
    details: dict[str, TacticalDetailValue] | None = None


@dataclass(frozen=True, slots=True)
class TacticalLayer:
    ply_number: int
    notes: tuple[TacticalNote, ...] = ()
    refutation_notes: tuple[TacticalNote, ...] = ()
