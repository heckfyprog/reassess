import math
import os
from collections.abc import Sequence

import chess
import chess.engine

from reassess.engines.models import PositionEval, PvLine, StockfishLayer
from reassess.games import GameRecord

STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")
MATE_SCORE = 10000
MIN_CANDIDATE_WIN_LOSS = 1.0
REFUTATION_KEEP_RATIO = 0.7

SHARP_WIN_GAP = 12.0
SHARP_MIN_BEST_WIN = 20.0
SHARP_MAX_SECOND_WIN = 85.0


def cp_to_win_percent(cp_white: int) -> float:
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp_white)) - 1.0)


def calc_losses(eval_before: int, eval_after: int, white: bool) -> tuple[int, float]:
    if white:
        cp_loss = max(0, eval_before - eval_after)
        win_before = cp_to_win_percent(eval_before)
        win_after = cp_to_win_percent(eval_after)
    else:
        cp_loss = max(0, (-eval_before) - (-eval_after))
        win_before = 100.0 - cp_to_win_percent(eval_before)
        win_after = 100.0 - cp_to_win_percent(eval_after)
    win_loss = max(0.0, round(win_before - win_after, 2))
    return cp_loss, win_loss


def _terminal_eval(board: chess.Board) -> int | None:
    outcome = board.outcome()
    if outcome is None:
        return None
    if outcome.winner is None:
        return 0
    return MATE_SCORE if outcome.winner == chess.WHITE else -MATE_SCORE


def _capture_square(board: chess.Board, uci: str) -> chess.Square | None:
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return None
    if move not in board.legal_moves or not board.is_capture(move):
        return None
    return move.to_square


def _eval_fen(
    sf: chess.engine.SimpleEngine,
    board: chess.Board,
    limit: chess.engine.Limit,
    multipv: int = 2,
) -> PositionEval:
    terminal = _terminal_eval(board)
    if terminal is not None:
        return PositionEval(eval_cp=terminal)

    infos = sf.analyse(board, limit, multipv=multipv)
    lines: list[PvLine] = []
    for info in infos:
        pov_score = info.get("score")
        if pov_score is None:
            continue
        cp_white = pov_score.white().score(mate_score=MATE_SCORE)
        if cp_white is None:
            continue
        pv = tuple(m.uci() for m in (info.get("pv") or ()))
        lines.append(PvLine(eval_cp=cp_white, pv=pv))

    if not lines:
        return PositionEval(eval_cp=0)

    return PositionEval(
        eval_cp=lines[0].eval_cp,
        best_pv=lines[0].pv,
        lines=tuple(lines),
    )


def analyze_stockfish(game: GameRecord, depth: int = 12) -> tuple[StockfishLayer, ...]:
    if not game.plies:
        return ()

    limit = chess.engine.Limit(depth=depth)
    evals: list[PositionEval] = []

    with chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH) as sf:
        evals.append(_eval_fen(sf, chess.Board(game.plies[0].fen_before), limit, multipv=2))

        for ply in game.plies:
            before = evals[-1]
            board_after = chess.Board(ply.fen_after)
            after = _eval_fen(sf, board_after, limit, multipv=2)

            best_before = before.best_pv[0] if before.best_pv else None
            if best_before and ply.uci == best_before:
                win_loss = 0.0
            else:
                _, win_loss = calc_losses(before.eval_cp, after.eval_cp, ply.is_white)

            if win_loss >= MIN_CANDIDATE_WIN_LOSS and not board_after.is_game_over():
                mpv = _eval_fen(sf, board_after, limit, multipv=3)
                if mpv.lines:
                    after = mpv

            evals.append(after)

    return build_stockfish_layer(game, evals)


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


def _sanitize_lines(board: chess.Board, lines: tuple[PvLine, ...]) -> tuple[PvLine, ...]:
    valid: list[PvLine] = []
    seen_first: set[str] = set()
    for line in lines:
        pv = _sanitize_pv(board, line.pv)
        if not pv or pv[0] in seen_first:
            continue
        seen_first.add(pv[0])
        valid.append(PvLine(eval_cp=line.eval_cp, pv=pv))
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


def _select_refuting_moves(
    lines: tuple[PvLine, ...],
    eval_before: int,
    win_loss: float,
    is_white: bool,
) -> tuple[str, ...]:
    min_line_loss = win_loss * REFUTATION_KEEP_RATIO
    refuting: list[str] = []
    for line in lines:
        if not line.pv:
            continue
        _, line_win_loss = calc_losses(eval_before, line.eval_cp, is_white)
        if line_win_loss >= min_line_loss and line.pv[0] not in refuting:
            refuting.append(line.pv[0])
    return tuple(refuting)


def _calc_sharpness(
    board_before: chess.Board,
    lines: tuple[PvLine, ...],
    prev_capture_sq: chess.Square | None,
    is_white: bool,
) -> tuple[int | None, float | None, bool]:
    if len(lines) < 2 or board_before.legal_moves.count() <= 1:
        return None, None, False

    eval1 = lines[0].eval_cp
    eval2 = lines[1].eval_cp
    w1_white = cp_to_win_percent(eval1)
    w2_white = cp_to_win_percent(eval2)
    w1 = w1_white if is_white else 100.0 - w1_white
    w2 = w2_white if is_white else 100.0 - w2_white
    pv_gap_win = max(0.0, round(w1 - w2, 2))

    is_sharp = (
        pv_gap_win >= SHARP_WIN_GAP and w1 >= SHARP_MIN_BEST_WIN and w2 <= SHARP_MAX_SECOND_WIN
    )
    if is_sharp and prev_capture_sq is not None and lines[0].pv:
        best_move = chess.Move.from_uci(lines[0].pv[0])
        if best_move.to_square == prev_capture_sq and board_before.is_capture(best_move):
            is_sharp = False

    return eval2, pv_gap_win, is_sharp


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
    board_before = chess.Board(game.plies[0].fen_before)
    prev_capture_sq: chess.Square | None = None

    for i, ply in enumerate(game.plies):
        before = evals[i]
        after = evals[i + 1]
        board_after = chess.Board(ply.fen_after)

        before_lines = _sanitize_lines(board_before, before.lines)
        if before_lines:
            best_move: str | None = before_lines[0].pv[0]
        elif before.best_pv:
            valid_before = _sanitize_pv(board_before, before.best_pv[:1])
            best_move = valid_before[0] if valid_before else None
        else:
            best_move = None

        second_eval_before, pv_gap_win, is_sharp = _calc_sharpness(
            board_before, before_lines, prev_capture_sq, ply.is_white
        )

        eval_before = before.eval_cp
        terminal = _terminal_eval(board_after)
        eval_after = terminal if terminal is not None else after.eval_cp

        if best_move and ply.uci == best_move:
            cp_loss, win_loss = 0, 0.0
        else:
            cp_loss, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

        after_lines = _sanitize_lines(board_after, after.lines)
        best_pv = after_lines[0].pv if after_lines else _sanitize_pv(board_after, after.best_pv)

        refuting: tuple[str, ...] = ()
        if win_loss >= MIN_CANDIDATE_WIN_LOSS and terminal is None:
            if after.refuting_moves:
                refuting = _sanitize_refuting(board_after, after.refuting_moves, best_pv)
            elif after_lines:
                refuting = _select_refuting_moves(after_lines, eval_before, win_loss, ply.is_white)
            else:
                refuting = _sanitize_refuting(board_after, (), best_pv)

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
                second_eval_before=second_eval_before,
                pv_gap_win=pv_gap_win,
                is_sharp=is_sharp,
            )
        )

        prev_capture_sq = _capture_square(board_before, ply.uci)
        board_before = board_after

    return tuple(analysis)
