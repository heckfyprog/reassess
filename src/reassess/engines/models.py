from dataclasses import dataclass
from enum import StrEnum

DEFAULT_ELO = 1500


@dataclass(frozen=True, slots=True)
class PositionEval:
    eval_cp: int
    best_pv: tuple[str, ...] = ()
    refuting_moves: tuple[str, ...] = ()


class MoveClass(StrEnum):
    BOOK = "book"
    GOOD = "good"
    FORCED = "forced"
    INACCURACY = "inaccuracy"
    MISTAKE = "mistake"
    BLUNDER = "blunder"


@dataclass(frozen=True, slots=True)
class StockfishLayer:
    ply_number: int
    eval_before: int
    eval_after: int
    cp_loss: int
    win_loss: float
    refuting_moves: tuple[str, ...] = ()
    best_pv: tuple[str, ...] = ()
    best_move: str | None = None


@dataclass(frozen=True, slots=True)
class MaiaLayer:
    ply_number: int
    opponent_elo: int | None
    refutation_prob: float | None
