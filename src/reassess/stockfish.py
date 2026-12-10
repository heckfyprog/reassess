import math
import os

import chess.engine

from reassess.models import GameRecord, StockfishLayer

STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")
MATE_SCORE = 10000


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


def _eval_fen(sf: chess.engine.SimpleEngine, fen: str, limit: chess.engine.Limit) -> int:
    info = sf.analyse(chess.Board(fen), limit)
    pov_score = info.get("score")
    if pov_score is None:
        return 0
    score = pov_score.white().score(mate_score=MATE_SCORE)
    return score if score is not None else 0


def analyze_stockfish(game: GameRecord, depth: int = 12) -> tuple[StockfishLayer, ...]:
    analysis: list[StockfishLayer] = []
    limit = chess.engine.Limit(depth=depth)

    with chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH) as sf:
        eval_before = _eval_fen(sf, game.plies[0].fen_before, limit)

        for ply in game.plies:
            eval_after = _eval_fen(sf, ply.fen_after, limit)
            cp_loss, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

            analysis.append(
                StockfishLayer(
                    ply_number=ply.number,
                    eval_before=eval_before,
                    eval_after=eval_after,
                    cp_loss=cp_loss,
                    win_loss=win_loss,
                )
            )
            eval_before = eval_after

    return tuple(analysis)
