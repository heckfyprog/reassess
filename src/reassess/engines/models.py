from dataclasses import dataclass
from enum import StrEnum

DEFAULT_ELO = 1500


@dataclass(frozen=True, slots=True)
class PvLine:
    eval_cp: int
    pv: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PositionEval:
    eval_cp: int
    best_pv: tuple[str, ...] = ()
    refuting_moves: tuple[str, ...] = ()
    lines: tuple[PvLine, ...] = ()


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
    second_eval_before: int | None = None
    pv_gap_win: float | None = None
    is_sharp: bool = False


@dataclass(frozen=True, slots=True)
class MaiaLayer:
    ply_number: int
    opponent_elo: int | None
    refutation_prob: float | None
    player_elo: int | None = None
    played_move_prob: float | None = None
