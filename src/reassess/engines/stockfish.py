import math
import os
from collections.abc import Sequence

import chess.engine

from reassess.engines.models import PositionEval, StockfishLayer
from reassess.games import GameRecord

STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")
MATE_SCORE = 10000
MIN_CANDIDATE_WIN_LOSS = 1.0
REFUTATION_KEEP_RATIO = 0.7


def cp_to_win_percent(cp_white: int) -> float:
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_white)) - 1.0)


def calc_losses(eval_before: int, eval_after: int, white: bool) -> tuple[int, float]:
    if white:
        cp_loss = max(0, eval_before - eval_after)
        win_before = cp_to_win_percent(eval_before)
        win_after = cp_to_win_percent(eval_after)
    else:
        cp_loss = max(0, (-eval_before) - (-eval_after))
        win_before = 100 - cp_to_win_percent(eval_before)
        win_after = 100 - cp_to_win_percent(eval_after)
    win_loss = max(0.0, round(win_before - win_after, 2))
    return cp_loss, win_loss


def _eval_fen(
    sf: chess.engine.SimpleEngine, fen: str, limit: chess.engine.Limit
) -> tuple[int, tuple[str, ...]]:
    info = sf.analyse(chess.Board(fen), limit)
    pov_score = info.get("score")
    score = pov_score.white().score(mate_score=MATE_SCORE) if pov_score is not None else None
    pv = info.get("pv") or ()
    return (score if score is not None else 0), tuple(m.uci() for m in pv)


def _find_refuting_moves(
    sf: chess.engine.SimpleEngine,
    fen_after: str,
    eval_before: int,
    win_loss: float,
    is_white: bool,
    limit: chess.engine.Limit,
    multipv: int = 3,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    board = chess.Board(fen_after)
    if board.is_game_over():
        return (), ()

    infos = sf.analyse(board, limit, multipv=multipv)
    min_line_loss = win_loss * REFUTATION_KEEP_RATIO
    refuting: list[str] = []
    best_pv: tuple[str, ...] = ()

    for idx, info in enumerate(infos):
        pov_score = info.get("score")
        pv = info.get("pv")
        if pov_score is None or not pv:
            continue

        if idx == 0:
            best_pv = tuple(m.uci() for m in pv)

        cp_white = pov_score.white().score(mate_score=MATE_SCORE)
        if cp_white is None:
            continue

        _, line_win_loss = calc_losses(eval_before, cp_white, is_white)
        if line_win_loss >= min_line_loss:
            refuting.append(pv[0].uci())

    return tuple(refuting), best_pv


def analyze_stockfish(game: GameRecord, depth: int = 12) -> tuple[StockfishLayer, ...]:
    if not game.plies:
        return ()

    analysis: list[StockfishLayer] = []
    limit = chess.engine.Limit(depth=depth)

    with chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH) as sf:
        eval_before, prev_best_pv = _eval_fen(sf, game.plies[0].fen_before, limit)

        for ply in game.plies:
            best_move = prev_best_pv[0] if prev_best_pv else None
            eval_after, best_pv = _eval_fen(sf, ply.fen_after, limit)
            cp_loss, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

            refuting: tuple[str, ...] = ()
            if win_loss >= MIN_CANDIDATE_WIN_LOSS:
                refuting, mpv_best_pv = _find_refuting_moves(
                    sf, ply.fen_after, eval_before, win_loss, ply.is_white, limit
                )
                if mpv_best_pv:
                    best_pv = mpv_best_pv
                else:
                    refuting = ()

            analysis.append(
                StockfishLayer(
                    ply_number=ply.number,
                    eval_before=eval_before,
                    eval_after=eval_after,
                    cp_loss=cp_loss,
                    win_loss=win_loss,
                    refuting_moves=refuting,
                    best_pv=best_pv,
                    best_move=best_move,
                )
            )
            eval_before = eval_after
            prev_best_pv = best_pv

    return tuple(analysis)


def _sanitize_pv(board: chess.Board, pv: tuple[str, ...]) -> tuple[str, ...]:
    sim = board.copy(stack=False)
    valid: list[str] = []
    for uci in pv:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            break
        if move not in sim.legal_moves:
            break
        sim.push(move)
        valid.append(uci)
    return tuple(valid)


def _sanitize_refuting(
    board: chess.Board,
    moves: tuple[str, ...],
    best_pv: tuple[str, ...],
) -> tuple[str, ...]:
    candidates = moves if moves else best_pv[:1]
    if not candidates:
        return ()
    valid: list[str] = []
    for uci in candidates:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            continue
        if move in board.legal_moves and uci not in valid:
            valid.append(uci)
    return tuple(valid)


def build_stockfish_layer(
    game: GameRecord,
    evals: Sequence[PositionEval],
) -> tuple[StockfishLayer, ...]:
    if not game.plies:
        return ()

    expected = len(game.plies) + 1
    if len(evals) != expected:
        raise ValueError(f"Expected {expected} position evals, got {len(evals)}")

    analysis: list[StockfishLayer] = []
    for i, ply in enumerate(game.plies):
        before = evals[i]
        eval_before = evals[i].eval_cp
        after = evals[i + 1]
        eval_after = after.eval_cp

        board_after = chess.Board(ply.fen_after)
        outcome = board_after.outcome()
        if outcome is not None:
            if outcome.winner is None:
                eval_after = 0
            else:
                eval_after = MATE_SCORE if outcome.winner == chess.WHITE else -MATE_SCORE

        if before.best_pv and ply.uci == before.best_pv[0]:
            cp_loss, win_loss = 0, 0.0
        else:
            cp_loss, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

        refuting: tuple[str, ...] = ()
        best_pv: tuple[str, ...] = ()
        best_move: str | None = None
        if win_loss >= MIN_CANDIDATE_WIN_LOSS:
            board_after = chess.Board(ply.fen_after)
            best_pv = _sanitize_pv(board_after, after.best_pv)
            refuting = _sanitize_refuting(board_after, after.refuting_moves, best_pv)

            if before.best_pv:
                board_before = chess.Board(ply.fen_before)
                valid_before = _sanitize_pv(board_before, before.best_pv)
                best_move = valid_before[0] if valid_before else None

        analysis.append(
            StockfishLayer(
                ply_number=ply.number,
                eval_before=eval_before,
                eval_after=eval_after,
                cp_loss=cp_loss,
                win_loss=win_loss,
                refuting_moves=refuting,
                best_pv=best_pv,
                best_move=best_move,
            )
        )

    return tuple(analysis)
