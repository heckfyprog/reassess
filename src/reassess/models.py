from dataclasses import dataclass
from enum import StrEnum


class MoveClass(StrEnum):
    BRILLIANT = "brilliant"
    GREAT = "great"
    EXCELLENT = "excellent"
    GOOD = "good"
    BOOK = "book"
    FORCED = "forced"
    INACCURACY = "inaccuracy"
    MISSTAKE = "misstake"
    BLUNDER = "blunder"


@dataclass(frozen=True)
class Ply:
    number: int
    piece: str  # Standart chess notation
    san: str
    uci: str
    fen_before: str
    fen_after: str

    @property
    def is_white(self) -> bool:
        return self.piece.isupper()


@dataclass(frozen=True)
class FullMove:
    number: int
    white_ply: Ply | None
    black_ply: Ply | None


@dataclass(frozen=True)
class GameHeaders:
    white: str | None = None
    black: str | None = None
    white_elo: int | None = None
    black_elo: int | None = None
    result: str | None = None
    event: str | None = None
    date: str | None = None
    time_control: str | None = None
    eco: str | None = None


@dataclass(frozen=True)
class GameRecord:
    headers: GameHeaders
    plies: tuple[Ply, ...]


@dataclass(frozen=True)
class PlyAnalysis:
    ply_number: int
    eval_before: str
    eval_after: str
    cp_loss: int
    win_loss: int
    refutation_prob: float
    practical_loss: float
    classification: MoveClass | None = None


@dataclass(frozen=True)
class GameAnalysis:
    mainline: GameRecord
    ply_analyses: tuple[PlyAnalysis, ...]
    white_accuracy: float
    black_accuracy: float
