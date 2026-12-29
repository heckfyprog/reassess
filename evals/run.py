import argparse
import json
import re
import threading
import tomllib
import webbrowser
from collections import defaultdict
from pathlib import Path

import chess
from precompute import CACHE_DIR, EVALS_DIR, GAMES_DIR, precompute_game

from reassess.contracts import serialize_game_analysis
from reassess.engines.models import PositionEval
from reassess.engines.stockfish import build_stockfish_layer
from reassess.games import import_game_from_pgn_file, to_record_game
from reassess.pipeline import analyze_game
from reassess.strategy.analyzer import detect_window_imbalances
from reassess.strategy.context import build_context
from reassess.strategy.imbalances.minor_pieces import analyze_minor_pieces
from reassess.strategy.imbalances.minor_pieces.bishops import classify_bishops
from reassess.strategy.imbalances.minor_pieces.knights import classify_knights
from reassess.strategy.imbalances.pawns import analyze_pawn_structures

CASES_DIR = EVALS_DIR / "cases"
REPORT_PATH = CACHE_DIR / "last_report.json"
BASELINE_PATH = CACHE_DIR / "baseline.json"

DETECTORS = {
    "minor_pieces": analyze_minor_pieces,
    "pawns": analyze_pawn_structures,
}


def _match_note(note: object, exp: str | dict) -> bool:
    if isinstance(exp, str):
        return getattr(note, "code", None) == exp
    if getattr(note, "code", None) != exp["code"]:
        return False
    if "impact" in exp and str(getattr(note, "impact", "")) != exp["impact"]:
        return False
    details = getattr(note, "details", None) or {}
    return all(details.get(k) == v for k, v in exp.items() if k not in ("code", "impact"))


def _load_game_analysis(
    game_id: str,
    depth: int,
    mem_cache: dict,
    *,
    auto_sf: bool = False,
    no_sf: bool = False,
) -> dict:
    if game_id in mem_cache:
        return mem_cache[game_id]

    record = to_record_game(import_game_from_pgn_file(GAMES_DIR / f"{game_id}.pgn"))
    sf_path = CACHE_DIR / f"{game_id}.sf{depth}.json"

    if not sf_path.exists() and not no_sf:
        run_sf = auto_sf
        if not run_sf:
            try:
                ans = (
                    input(
                        f"Кеш Stockfish для '{game_id}' (depth {depth}) не найден. "
                        f"Запустить анализ Stockfish (depth {depth})? [y/N]: "
                    )
                    .strip()
                    .lower()
                )
                run_sf = ans in ("y", "yes", "д", "да")
            except EOFError:
                run_sf = False
        if run_sf:
            precompute_game(game_id, depth=depth)

    if sf_path.exists():
        raw = json.loads(sf_path.read_text(encoding="utf-8"))["evals"]
        pos_evals = [
            PositionEval(e["eval_cp"], tuple(e["best_pv"]), tuple(e.get("refuting_moves", ())))
            for e in raw
        ]
        analysis = analyze_game(record, precomputed_sf=build_stockfish_layer(record, pos_evals))
    else:
        analysis = analyze_game(record, precomputed_sf=())

    mem_cache[game_id] = serialize_game_analysis(analysis)
    return mem_cache[game_id]


def _check_bishop_types(board: chess.Board, expected: dict) -> list[str]:
    ctx = build_context(board)
    by_side = {
        "white": classify_bishops(ctx, chess.WHITE),
        "black": classify_bishops(ctx, chess.BLACK),
    }
    errs: list[str] = []
    for key, want in expected.items():
        side, b_color = key.split("_", 1)
        got = by_side[side].get(b_color)
        allowed = [want] if isinstance(want, str) else list(want)
        if got not in allowed:
            errs.append(f"BISHOP_TYPE {key}: got={got!r}, expected={want!r}")
    return errs


def _check_knight_types(board: chess.Board, expected: dict) -> list[str]:
    ctx = build_context(board)
    by_side = {
        "white": {
            chess.square_name(sq): kt for sq, kt in classify_knights(ctx, chess.WHITE).items()
        },
        "black": {
            chess.square_name(sq): kt for sq, kt in classify_knights(ctx, chess.BLACK).items()
        },
    }
    errs: list[str] = []
    for key, want in expected.items():
        side, sq_name = key.split("_", 1)
        got = by_side[side].get(sq_name)
        allowed = [want] if isinstance(want, str) else list(want)
        if got not in allowed:
            errs.append(f"KNIGHT_TYPE {key}: got={got!r}, expected={want!r}")
    return errs


def _eval_case(
    case: dict, depth: int, mem_cache: dict, *, auto_sf: bool, no_sf: bool
) -> tuple[bool, list[str], dict]:
    errors: list[str] = []
    actual: dict = {}

    if "bishop_type" in case or "knight_type" in case:
        if "fen" in case:
            board = chess.Board(case["fen"])
            for san in case.get("moves", "").split():
                board.push_san(san)
        else:
            game_payload = _load_game_analysis(
                case["game"], depth, mem_cache, auto_sf=auto_sf, no_sf=no_sf
            )
            ply_data = game_payload["plies"][case["ply"] - 1]
            board = chess.Board(ply_data["fen_after"])
        ctx = build_context(board)
        if "bishop_type" in case:
            errors.extend(_check_bishop_types(board, case["bishop_type"]))
            actual["bishop_type"] = {
                "white": classify_bishops(ctx, chess.WHITE),
                "black": classify_bishops(ctx, chess.BLACK),
            }
        if "knight_type" in case:
            errors.extend(_check_knight_types(board, case["knight_type"]))
            actual["knight_type"] = {
                "white": {
                    chess.square_name(sq): kt
                    for sq, kt in classify_knights(ctx, chess.WHITE).items()
                },
                "black": {
                    chess.square_name(sq): kt
                    for sq, kt in classify_knights(ctx, chess.BLACK).items()
                },
            }
        return not errors, errors, actual

    if "fen" in case:
        b0 = chess.Board(case["fen"])
        b1 = b0.copy()
        for san in case.get("moves", "").split():
            b1.push_san(san)
        det = case.get("detector")
        notes = (
            DETECTORS[det](build_context(b0), build_context(b1))
            if det in DETECTORS
            else detect_window_imbalances(b0, b1)
        )
        cls = None
    else:
        game_payload = _load_game_analysis(
            case["game"], depth, mem_cache, auto_sf=auto_sf, no_sf=no_sf
        )
        ply_data = game_payload["plies"][case["ply"] - 1]
        notes = [type("N", (), n)() for n in ply_data.get("notes", ())]
        cls = ply_data.get("classification")

    actual["notes"] = [
        {
            "category": str(getattr(n, "category", "")),
            "code": getattr(n, "code", None),
            "impact": str(getattr(n, "impact", "")),
            "details": dict(getattr(n, "details", None) or {}),
        }
        for n in notes
    ]

    for exp in case.get("expect", ()):
        if not any(_match_note(n, exp) for n in notes):
            errors.append(f"MISSING  {exp}")

    actual_codes = {getattr(n, "code", None) for n in notes}
    for bad in case.get("forbid", ()):
        if bad in actual_codes:
            errors.append(f"FORBID   {bad}")

    allowed_cls = case.get("class")
    if allowed_cls and cls not in allowed_cls:
        errors.append(f"CLASS    got={cls!r}, expected={allowed_cls}")

    if errors:
        got = [(getattr(n, "code", None), str(getattr(n, "impact", ""))) for n in notes]
        errors.append(f"ACTUAL   {got}")

    return not errors, errors, actual


def _resolve_move_ply(plies: list[dict], move_spec: str) -> int:
    if move_spec.strip().isdigit():
        return int(move_spec.strip())
    m = re.fullmatch(r"(\d+)\s*(\.\.\.|\.)\s*(\S+)", move_spec.strip())
    if not m:
        raise ValueError(
            f"Use ply number or notation like '17. Nd5' / '17...Bg4', got: {move_spec!r}"
        )
    move_num, dots, san = int(m.group(1)), m.group(2), m.group(3)
    want_white = dots == "."
    for p in plies:
        if (
            p["move_number"] == move_num
            and p["is_white"] == want_white
            and p["san"].rstrip("+#") == san.rstrip("+#")
        ):
            return p["ply_number"]
    raise ValueError(f"Move {move_spec!r} not found")


def _inspect_game(
    game_id: str, depth: int, move_spec: str | None, notes_only: bool, *, auto_sf: bool, no_sf: bool
) -> None:
    payload = _load_game_analysis(game_id, depth, {}, auto_sf=auto_sf, no_sf=no_sf)
    plies = payload["plies"]
    target_ply = _resolve_move_ply(plies, move_spec) if move_spec else None

    for p in plies:
        if target_ply is not None and p["ply_number"] != target_ply:
            continue
        notes = p.get("notes", [])
        if notes_only and not notes:
            continue
        sep = "." if p["is_white"] else "..."
        print(
            f"ply {p['ply_number']:3d} | {p['move_number']}{sep}{p['san']:<7s} | "
            f"eval={p['eval_text']:>6s} | {p['classification']}"
        )
        for n in notes:
            det = f" {n['details']}" if n.get("details") else ""
            print(f"         [{n['category']}] {n['code']} ({n['impact']}){det}")


def _serve_view(depth: int, port: int) -> None:
    import uvicorn
    from fastapi import FastAPI
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    import reassess.web

    web_dir = Path(reassess.web.__file__).resolve().parent
    app = FastAPI(title="Reassess Evals")
    app.mount("/static", StaticFiles(directory=web_dir / "static"), name="static")
    if (web_dir / "dev").is_dir():
        app.mount("/dev-assets", StaticFiles(directory=web_dir / "dev"), name="dev-assets")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(EVALS_DIR / "viewer.html")

    @app.get("/api/evals/state")
    def state() -> dict:
        report = (
            json.loads(REPORT_PATH.read_text(encoding="utf-8"))
            if REPORT_PATH.exists()
            else {"items": [], "games": {}}
        )
        games = (
            [
                {
                    "id": (gid := p.relative_to(GAMES_DIR).with_suffix("").as_posix()),
                    "has_cache": (CACHE_DIR / f"{gid}.sf{depth}.json").exists(),
                }
                for p in sorted(GAMES_DIR.rglob("*.pgn"))
            ]
            if GAMES_DIR.is_dir()
            else []
        )
        return {
            "items": report.get("items", []),
            "games": report.get("games", {}),
            "available_games": games,
        }

    @app.get("/api/evals/game/{game_id:path}")
    def game(game_id: str) -> dict:
        return _load_game_analysis(game_id, depth, {}, no_sf=True)

    @app.get("/api/evals/position")
    def position(fen: str, moves: str = "", detector: str = "") -> dict:
        b0 = chess.Board(fen)
        b1 = b0.copy()
        plies = []
        for idx, san in enumerate(moves.split(), 1):
            move = b1.parse_san(san)
            fen_before = b1.fen()
            is_white = b1.turn == chess.WHITE
            piece = b1.piece_at(move.from_square)
            b1.push(move)
            plies.append(
                {
                    "ply_number": idx,
                    "move_number": (idx + 1) // 2,
                    "is_white": is_white,
                    "san": san,
                    "uci": move.uci(),
                    "piece": piece.symbol() if piece else "P",
                    "fen_before": fen_before,
                    "fen_after": b1.fen(),
                    "eval_after": 0,
                    "eval_text": "0.0",
                    "win_percent": 50.0,
                    "cp_loss": 0,
                    "win_loss": 0.0,
                    "practical_loss": 0.0,
                    "classification": "good",
                    "notes": [],
                    "refutation_notes": [],
                }
            )
        notes = (
            DETECTORS[detector](build_context(b0), build_context(b1))
            if detector in DETECTORS
            else detect_window_imbalances(b0, b1)
        )
        serialized = [
            {
                "category": str(n.category),
                "code": n.code,
                "impact": str(n.impact),
                "details": dict(n.details) if n.details else {},
            }
            for n in notes
        ]
        if plies:
            plies[0]["notes"] = serialized
        return {
            "headers": {"white": "Position", "black": "", "result": "*"},
            "initial_fen": fen,
            "white_accuracy": 0.0,
            "black_accuracy": 0.0,
            "plies": plies,
        }

    url = f"http://127.0.0.1:{port}"
    print(f"[view] {url}")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def _collect_stats(depth: int, *, auto_sf: bool, no_sf: bool) -> dict:
    code_counts: dict[str, int] = defaultdict(int)
    cat_counts: dict[str, int] = defaultdict(int)
    cls_counts: dict[str, int] = defaultdict(int)
    bad_total = 0
    bad_explained = 0
    total_plies = 0
    per_game: dict[str, dict[str, int]] = {}

    pgns = sorted(GAMES_DIR.rglob("*.pgn")) if GAMES_DIR.is_dir() else []
    for pgn in pgns:
        gid = pgn.relative_to(GAMES_DIR).with_suffix("").as_posix()
        payload = _load_game_analysis(gid, depth, {}, auto_sf=auto_sf, no_sf=no_sf)
        game_codes: dict[str, int] = defaultdict(int)
        for p in payload["plies"]:
            total_plies += 1
            cls = p.get("classification", "good")
            cls_counts[cls] += 1
            notes = p.get("notes", [])
            if cls in ("inaccuracy", "mistake", "blunder"):
                bad_total += 1
                if notes:
                    bad_explained += 1
            for n in notes:
                code = n["code"]
                code_counts[code] += 1
                cat_counts[n["category"]] += 1
                game_codes[code] += 1
        per_game[gid] = dict(sorted(game_codes.items()))

    return {
        "games": len(pgns),
        "plies": total_plies,
        "bad_total": bad_total,
        "bad_explained": bad_explained,
        "codes": dict(sorted(code_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "categories": dict(sorted(cat_counts.items())),
        "classifications": dict(sorted(cls_counts.items())),
        "per_game": per_game,
    }


def _print_stats(stats: dict, baseline: dict | None = None) -> None:
    print(f"=== Analyzer Stats ({stats['games']} games, {stats['plies']} plies) ===")
    bad_tot = stats["bad_total"]
    bad_exp = stats["bad_explained"]
    cov = (bad_exp / bad_tot * 100) if bad_tot else 0.0
    print(f"  Bad moves covered: {bad_exp}/{bad_tot} ({cov:.1f}%)")

    print("\n  Note codes:")
    base_codes = baseline.get("codes", {}) if baseline else {}
    all_codes = sorted(
        set(stats["codes"]) | set(base_codes), key=lambda c: (-stats["codes"].get(c, 0), c)
    )
    for code in all_codes:
        cur = stats["codes"].get(code, 0)
        if baseline:
            diff = cur - base_codes.get(code, 0)
            delta = f" ({diff:+d})" if diff else ""
            print(f"    {code:28s} {cur:4d}{delta}")
        else:
            print(f"    {code:28s} {cur:4d}")

    print("\n  Classifications:")
    for cls, cnt in stats["classifications"].items():
        print(f"    {cls:16s} {cnt:4d}")


def main() -> None:
    p = argparse.ArgumentParser(description="Run chess benchmarks from evals/cases/*.toml")
    p.add_argument("--only", help="Filter by tag, detector, or filename")
    p.add_argument("--mode", choices=("position", "game"))
    p.add_argument("--depth", type=int, default=24)
    p.add_argument("--yes", action="store_true", help="Auto-run Stockfish if cache is missing")
    p.add_argument("--no-sf", action="store_true", help="Skip Stockfish if cache is missing")
    p.add_argument("--no-save-report", action="store_true")
    p.add_argument(
        "--stats",
        action="store_true",
        help="Analyze note frequencies & error coverage across all games",
    )
    p.add_argument(
        "--save-baseline", action="store_true", help="Save current --stats as baseline.json"
    )
    p.add_argument(
        "--diff", action="store_true", help="Compare current --stats against baseline.json"
    )
    p.add_argument("--inspect", metavar="GAME_ID", help="Inspect plies & notes of a game")
    p.add_argument("--move", help="Filter --inspect by move (e.g. '17. Nd5') or ply number")
    p.add_argument(
        "--notes-only", action="store_true", help="With --inspect, show only plies with notes"
    )
    p.add_argument("--view", action="store_true", help="Open web UI for last report & games")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()

    if args.view:
        _serve_view(args.depth, args.port)
        return

    if args.inspect:
        _inspect_game(
            args.inspect, args.depth, args.move, args.notes_only, auto_sf=args.yes, no_sf=args.no_sf
        )
        return

    if args.stats or args.save_baseline or args.diff:
        stats = _collect_stats(args.depth, auto_sf=args.yes, no_sf=args.no_sf)
        baseline = (
            json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
            if args.diff and BASELINE_PATH.exists()
            else None
        )
        _print_stats(stats, baseline)
        if args.save_baseline:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            BASELINE_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
            print(f"\nBaseline saved -> {BASELINE_PATH}")
        return

    mem_cache: dict = {}
    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    report_items: list[dict] = []

    for path in sorted(CASES_DIR.rglob("*.toml")):
        path_tags = set(path.relative_to(CASES_DIR).with_suffix("").parts)
        for case in tomllib.loads(path.read_text(encoding="utf-8")).get("case", []):
            mode = "position" if "fen" in case else "game"
            tags = set(case.get("tags", ())) | path_tags | {case.get("detector", "")}
            if (args.mode and mode != args.mode) or (args.only and args.only not in tags):
                continue
            if not any(
                case.get(k) for k in ("expect", "forbid", "class", "bishop_type", "knight_type")
            ):
                continue

            ok, errs, actual = _eval_case(
                case, args.depth, mem_cache, auto_sf=args.yes, no_sf=args.no_sf
            )
            bucket = case.get("detector") or path.stem
            stats[bucket][1] += 1
            stats[bucket][0] += int(ok)

            print(
                f"[{'PASS' if ok else 'FAIL'}] {path.stem}::{case['id']} — {case.get('source', '')}"
            )
            if not ok:
                if desc := case.get("desc"):
                    print(f"       desc: {desc}")
                for e in errs:
                    print(f"       {e}")

            report_items.append(
                {
                    "id": case["id"],
                    "file": path.stem,
                    "suite": path.parent.name if path.parent != CASES_DIR else "",
                    "mode": mode,
                    "tags": sorted(tags),
                    "game": case.get("game"),
                    "ply": case.get("ply"),
                    "fen": case.get("fen"),
                    "moves": case.get("moves", ""),
                    "detector": case.get("detector", ""),
                    "source": case.get("source", ""),
                    "desc": case.get("desc", ""),
                    "expect": case.get("expect", []),
                    "forbid": case.get("forbid", []),
                    "bishop_type": case.get("bishop_type"),
                    "knight_type": case.get("knight_type"),
                    "actual": actual,
                    "ok": ok,
                    "errors": errs,
                }
            )

    print("\n--- Summary ---")
    tot_ok = sum(v[0] for v in stats.values())
    tot_all = sum(v[1] for v in stats.values())
    for name, (ok_n, all_n) in sorted(stats.items()):
        print(f"  {name:16s} {ok_n}/{all_n} ({ok_n / all_n * 100:.0f}%)")
    pct = (tot_ok / tot_all * 100) if tot_all else 0.0
    print(f"  {'TOTAL':16s} {tot_ok}/{tot_all} ({pct:.1f}%)")

    if not args.no_save_report:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps({"items": report_items, "games": mem_cache}, indent=2), encoding="utf-8"
        )
        print(f"\nReport saved -> {REPORT_PATH}")


if __name__ == "__main__":
    main()
