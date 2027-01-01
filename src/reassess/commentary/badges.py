from enum import StrEnum

import chess

from reassess.engines.models import MaiaLayer, MoveClass, StockfishLayer
from reassess.engines.stockfish import cp_to_win_percent
from reassess.games import Ply
from reassess.strategy.models import ImbalanceImpact, StrategyLayer
from reassess.tactics.models import TacticalCategory, TacticalImpact, TacticalLayer

SKIP_CLASSES = frozenset({MoveClass.BOOK, MoveClass.FORCED})
SEVERE_ERRORS = frozenset({MoveClass.MISTAKE, MoveClass.BLUNDER})


BRILLIANT_MAX_WIN_LOSS = 1.0
BRILLIANT_MAX_WIN_BEFORE = 92.0
BRILLIANT_MIN_WIN_AFTER = 35.0
BRILLIANT_SAC_MAX_PROB = 0.35
BRILLIANT_SAC_FALLBACK_GAP = 18.0
BRILLIANT_QUIET_MIN_GAP = 22.0
BRILLIANT_QUIET_MAX_PROB = 0.08

GREAT_MAX_WIN_LOSS = 1.5
GREAT_MIN_WIN_AFTER = 30.0
GREAT_MIN_GAP = 15.0
GREAT_MAX_PROB = 0.35

SACRIFICE_MIN_NET_LOSS = 2


_PIECE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}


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


def _see_on_square(board: chess.Board, target_sq: chess.Square) -> int:
    sim = board.copy(stack=False)
    gains: list[int] = []

    while True:
        victim = sim.piece_at(target_sq)
        if victim is None:
            break

        captures = [m for m in sim.legal_moves if m.to_square == target_sq and sim.is_capture(m)]
        if not captures:
            break

        best_cap = min(
            captures,
            key=lambda m: _PIECE_VALUES.get(sim.piece_type_at(m.from_square) or chess.PAWN, 0),
        )
        gain = _PIECE_VALUES.get(victim.piece_type, 0)
        if best_cap.promotion is not None:
            gain += _PIECE_VALUES.get(best_cap.promotion, 0) - _PIECE_VALUES[chess.PAWN]

        gains.append(gain if not gains else gain - gains[-1])
        sim.push(best_cap)

    if not gains:
        return 0

    for i in range(len(gains) - 1, 0, -1):
        gains[i - 1] = -max(-gains[i - 1], gains[i])
    return max(0, gains[0])


def _is_sacrifice(ply: Ply) -> bool:
    board_before = chess.Board(ply.fen_before)
    board_after = chess.Board(ply.fen_after)
    if board_after.is_checkmate():
        return False

    move = chess.Move.from_uci(ply.uci)
    immediate_gain = 0
    if board_before.is_en_passant(move):
        immediate_gain += _PIECE_VALUES[chess.PAWN]
    else:
        captured = board_before.piece_at(move.to_square)
        if captured is not None:
            immediate_gain += _PIECE_VALUES.get(captured.piece_type, 0)

    if move.promotion is not None:
        immediate_gain += _PIECE_VALUES.get(move.promotion, 0) - _PIECE_VALUES[chess.PAWN]

    target_squares = {m.to_square for m in board_after.legal_moves if board_after.is_capture(m)}
    if not target_squares:
        return False

    max_see = max(_see_on_square(board_after, sq) for sq in target_squares)
    return (max_see - immediate_gain) >= SACRIFICE_MIN_NET_LOSS


def detect_badges(
    ply: Ply,
    classification: MoveClass,
    practical_loss: float,
    sf: StockfishLayer | None,
    maia: MaiaLayer | None,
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

    if sf.is_sharp and sf.pv_gap_win is not None and practical_loss < 1.0:
        gap = sf.pv_gap_win
        played_prob = maia.played_move_prob if maia is not None else None
        is_queen_promo = chess.Move.from_uci(ply.uci).promotion == chess.QUEEN

        can_brilliant = (
            sf.win_loss <= BRILLIANT_MAX_WIN_LOSS
            and win_before <= BRILLIANT_MAX_WIN_BEFORE
            and win_after >= BRILLIANT_MIN_WIN_AFTER
        )
        is_sac_brilliant = (
            can_brilliant
            and _is_sacrifice(ply)
            and (
                played_prob <= BRILLIANT_SAC_MAX_PROB
                if played_prob is not None
                else gap >= BRILLIANT_SAC_FALLBACK_GAP
            )
        )
        is_quiet_brilliant = (
            can_brilliant
            and not is_queen_promo
            and played_prob is not None
            and played_prob <= BRILLIANT_QUIET_MAX_PROB
            and gap >= BRILLIANT_QUIET_MIN_GAP
        )

        if is_sac_brilliant or is_quiet_brilliant:
            badges.append(MoveBadge.BRILLIANT)
        elif (
            sf.win_loss <= GREAT_MAX_WIN_LOSS
            and win_after >= GREAT_MIN_WIN_AFTER
            and gap >= GREAT_MIN_GAP
            and not is_queen_promo
            and (played_prob is None or played_prob <= GREAT_MAX_PROB)
        ):
            badges.append(MoveBadge.GREAT)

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
