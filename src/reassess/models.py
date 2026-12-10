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
    MISTAKE = "mistake"
    BLUNDER = "blunder"


@dataclass(frozen=True, slots=True)
class Ply:
    number: int
    piece: str
    san: str
    uci: str
    fen_before: str
    fen_after: str

    @property
    def is_white(self) -> bool:
        return self.piece.isupper()


@dataclass(frozen=True, slots=True)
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


@dataclass(frozen=True, slots=True)
class GameRecord:
    headers: GameHeaders
    plies: tuple[Ply, ...]


@dataclass(frozen=True, slots=True)
class StockfishLayer:
    ply_number: int
    eval_before: int
    eval_after: int
    cp_loss: int
    win_loss: float
    refuting_moves: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class MaiaLayer:
    ply_number: int
    opponent_elo: int | None
    refutation_prob: float


@dataclass(frozen=True, slots=True)
class ImbalanceNote:
    kind: str
    description: str


@dataclass(frozen=True, slots=True)
class ImbalanceLayer:
    ply_number: int
    notes: tuple[ImbalanceNote, ...]


@dataclass(frozen=True, slots=True)
class PlyAnalysis:
    ply_number: int
    engine: StockfishLayer | None
    human: MaiaLayer | None
    imbalances: ImbalanceLayer | None
    practical_loss: float
    classification: MoveClass
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class GameAnalysis:
    mainline: GameRecord
    ply_analyses: tuple[PlyAnalysis, ...]
    white_accuracy: float
    black_accuracy: float

    @property
    def comments(self) -> tuple[PlyAnalysis, ...]:
        return tuple(p for p in self.ply_analyses if p.comment is not None)
