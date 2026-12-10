import math
import os

import chess.engine

from reassess.models import GameRecord, StockfishLayer

STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")
MATE_SCORE = 10000
MIN_CANDIDATE_WIN_LOSS = 3.0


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
) -> tuple[int, str | None]:

    info = sf.analyse(chess.Board(fen), limit)
    pov_score = info.get("score")
    score = pov_score.white().score(mate_score=MATE_SCORE) if pov_score is not None else None
    pv = info.get("pv", [])
    best_reply = pv[0].uci() if pv else None
    return (score if score is not None else 0), best_reply


def analyze_stockfish(game: GameRecord, depth: int = 12) -> tuple[StockfishLayer, ...]:
    if not game.plies:
        return ()

    analysis: list[StockfishLayer] = []
    limit = chess.engine.Limit(depth=depth)

    with chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH) as sf:
        eval_before, _ = _eval_fen(sf, game.plies[0].fen_before, limit)

        for ply in game.plies:
            eval_after, best_reply = _eval_fen(sf, ply.fen_after, limit)
            cp_loss, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

            refuting = (
                (best_reply,)
                if win_loss >= MIN_CANDIDATE_WIN_LOSS and best_reply is not None
                else ()
            )

            analysis.append(
                StockfishLayer(
                    ply_number=ply.number,
                    eval_before=eval_before,
                    eval_after=eval_after,
                    cp_loss=cp_loss,
                    win_loss=win_loss,
                    refuting_moves=refuting,
                )
            )
            eval_before = eval_after

    return tuple(analysis)
