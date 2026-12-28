import argparse
import json
import os
import shutil
import time
from pathlib import Path

import chess
import chess.engine

from reassess.engines.stockfish import (
    MATE_SCORE,
    MIN_CANDIDATE_WIN_LOSS,
    REFUTATION_KEEP_RATIO,
    calc_losses,
)
from reassess.games import import_game_from_pgn_file, to_record_game

EVALS_DIR = Path(__file__).resolve().parent
GAMES_DIR = EVALS_DIR / "games"
CACHE_DIR = EVALS_DIR / "cache"
STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")
DEFAULT_THREADS = max(1, (os.cpu_count() or 4) - 1)
DEFAULT_HASH_MB = 512
DEFAULT_MAX_TIME = 300.0


def eval_fen(
    sf: chess.engine.SimpleEngine, fen: str, limit: chess.engine.Limit
) -> tuple[int, list[str]]:
    info = sf.analyse(chess.Board(fen), limit)
    pov = info.get("score")
    cp = pov.white().score(mate_score=MATE_SCORE) if pov is not None else 0
    pv = [m.uci() for m in (info.get("pv") or ())]
    return (cp or 0), pv


def find_refuting_moves(
    sf: chess.engine.SimpleEngine,
    fen_after: str,
    eval_before: int,
    win_loss: float,
    is_white: bool,
    limit: chess.engine.Limit,
    multipv: int = 3,
) -> tuple[list[str], list[str]]:
    board = chess.Board(fen_after)
    if board.is_game_over():
        return [], []

    infos = sf.analyse(board, limit, multipv=multipv)
    min_line_loss = win_loss * REFUTATION_KEEP_RATIO
    refuting: list[str] = []
    best_pv: list[str] = []

    for idx, info in enumerate(infos):
        pov = info.get("score")
        pv = info.get("pv")
        if pov is None or not pv:
            continue
        if idx == 0:
            best_pv = [m.uci() for m in pv]
        cp_white = pov.white().score(mate_score=MATE_SCORE)
        if cp_white is None:
            continue
        _, line_win_loss = calc_losses(eval_before, cp_white, is_white)
        if line_win_loss >= min_line_loss:
            refuting.append(pv[0].uci())

    return refuting, best_pv


def precompute_game(
    game_id: str,
    depth: int = 24,
    threads: int = DEFAULT_THREADS,
    hash_mb: int = DEFAULT_HASH_MB,
    max_time: float = DEFAULT_MAX_TIME,
    force: bool = False,
) -> Path:
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pgn_path = GAMES_DIR / f"{game_id}.pgn"
    out = CACHE_DIR / f"{game_id}.sf{depth}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and not force:
        print(f"[skip] {game_id} (cached @ sf{depth})")
        return out

    record = to_record_game(import_game_from_pgn_file(pgn_path))
    total = len(record.plies) + 1
    limit = chess.engine.Limit(depth=depth, time=max_time)
    refute_limit = chess.engine.Limit(depth=min(depth, 18), time=min(max_time, 60.0))
    print(
        f"[run ] {game_id}: {total} positions @ depth {depth} "
        f"(threads={threads}, hash={hash_mb}MB, max_time={max_time:.0f}s)..."
    )

    evals = []
    t_start = time.monotonic()
    with chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH) as sf:
        sf.configure({"Threads": threads, "Hash": hash_mb})
        t0 = time.monotonic()
        eval_before, pv0 = eval_fen(sf, record.plies[0].fen_before, limit)
        evals.append({"eval_cp": eval_before, "best_pv": pv0[:10], "refuting_moves": pv0[:1]})
        dt = time.monotonic() - t0
        print(f"  [ 1/{total}] start       eval={eval_before / 100:+6.2f}  ({dt:.1f}s)", flush=True)

        for i, ply in enumerate(record.plies, 2):
            t0 = time.monotonic()
            eval_after, pv = eval_fen(sf, ply.fen_after, limit)
            _, win_loss = calc_losses(eval_before, eval_after, ply.is_white)

            refuting = pv[:1]
            if win_loss >= MIN_CANDIDATE_WIN_LOSS:
                mpv_ref, mpv_best = find_refuting_moves(
                    sf, ply.fen_after, eval_before, win_loss, ply.is_white, refute_limit
                )
                if mpv_best and not pv:
                    pv = mpv_best
                if mpv_ref:
                    refuting = mpv_ref

            evals.append({"eval_cp": eval_after, "best_pv": pv[:10], "refuting_moves": refuting})
            eval_before = eval_after

            dt = time.monotonic() - t0
            avg = (time.monotonic() - t_start) / i
            eta = int(avg * (total - i))
            move_num = (ply.number + 1) // 2
            sep = "." if ply.is_white else "..."
            label = f"{move_num}{sep}{ply.san}"
            print(
                f"  [{i:>{len(str(total))}}/{total}] {label:<11s} "
                f"eval={eval_after / 100:+6.2f}  ({dt:.1f}s, ~{eta}s left)",
                flush=True,
            )

    out.write_text(
        json.dumps({"game": game_id, "depth": depth, "evals": evals}, indent=2),
        encoding="utf-8",
    )
    print(f"[done] -> {out}")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Precompute Stockfish cache for evals/games/*.pgn")
    p.add_argument("--add", help="Copy a .pgn file into evals/games/ and precompute it")
    p.add_argument("--id", help="Game ID when using --add (default: filename stem)")
    p.add_argument("--game", help="Only precompute a specific game ID")
    p.add_argument("--depth", type=int, default=24)
    p.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    p.add_argument("--hash", type=int, default=DEFAULT_HASH_MB, help="Stockfish Hash size in MB")
    p.add_argument(
        "--max-time",
        type=float,
        default=DEFAULT_MAX_TIME,
        help="Max seconds per position (default: 300)",
    )
    p.add_argument("--force", action="store_true")
    args = p.parse_args()

    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    if args.add:
        src = Path(args.add).expanduser().resolve()
        gid = args.id or src.stem
        dest = GAMES_DIR / f"{gid}.pgn"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        print(f"[add ] {src.name} -> {gid}.pgn")
        precompute_game(
            gid,
            depth=args.depth,
            threads=args.threads,
            hash_mb=args.hash,
            max_time=args.max_time,
            force=args.force,
        )
        return

    targets = (
        [args.game]
        if args.game
        else sorted(
            p.relative_to(GAMES_DIR).with_suffix("").as_posix() for p in GAMES_DIR.rglob("*.pgn")
        )
    )
    for gid in targets:
        precompute_game(
            gid,
            depth=args.depth,
            threads=args.threads,
            hash_mb=args.hash,
            max_time=args.max_time,
            force=args.force,
        )


if __name__ == "__main__":
    main()
