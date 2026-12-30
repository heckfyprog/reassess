import argparse
import json
import os
import re
import shutil
import sys
import threading
import tomllib
import webbrowser
from collections import defaultdict
from dataclasses import dataclass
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

SUITE_ORDER: dict[str, int] = {
    "static": 0,
    "imbalances": 1,
    "puzzles": 2,
    "full_games": 3,
}

TOPIC_ORDER: dict[str, int] = {
    "bishops": 0,
    "knights": 1,
    "bishops_vs_knights": 2,
    "two_bishops_vs_two_knights": 3,
    "minor_pieces": 4,
    "pawns": 5,
}

THEME_ORDER: dict[str, int] = {
    "minor_pieces": 0,
    "pawns": 1,
}

STEM_TO_THEME: dict[str, str] = {
    "bishops": "minor_pieces",
    "knights": "minor_pieces",
    "bishops_vs_knights": "minor_pieces",
    "two_bishops_vs_two_knights": "minor_pieces",
    "minor_pieces": "minor_pieces",
    "pawns": "pawns",
}


class _Palette:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled and text else text

    def bold(self, text: str) -> str:
        return self._wrap(text, "1")

    def dim(self, text: str) -> str:
        return self._wrap(text, "2")

    def green(self, text: str, *, bold: bool = False) -> str:
        return self._wrap(text, "1;32" if bold else "32")

    def red(self, text: str, *, bold: bool = False) -> str:
        return self._wrap(text, "1;31" if bold else "31")

    def yellow(self, text: str, *, bold: bool = False) -> str:
        return self._wrap(text, "1;33" if bold else "33")

    def cyan(self, text: str, *, bold: bool = False) -> str:
        return self._wrap(text, "1;36" if bold else "36")

    def blue(self, text: str, *, bold: bool = False) -> str:
        return self._wrap(text, "1;94" if bold else "94")


def _make_palette(no_color: bool = False) -> _Palette:
    if no_color or os.getenv("NO_COLOR"):
        return _Palette(False)
    if os.getenv("FORCE_COLOR"):
        return _Palette(True)
    return _Palette(sys.stdout.isatty())


def _truncate(text: str, width: int) -> str:
    if width <= 0 or len(text) <= width:
        return text
    if width <= 1:
        return text[:width]
    return f"{text[: width - 1]}…"


def _pad(text: str, width: int, *, align: str = "left") -> str:
    clipped = _truncate(text, width)
    pad_len = max(0, width - len(clipped))
    if align == "right":
        return (" " * pad_len) + clipped
    return clipped + (" " * pad_len)


@dataclass(frozen=True, slots=True)
class _CaseSpec:
    suite: str
    file_stem: str
    group_label: str
    mode: str
    tags: frozenset[str]
    case: dict


@dataclass(slots=True)
class _EvalRow:
    spec: _CaseSpec
    ok: bool
    errors: list[str]
    actual: dict
    target_label: str


def _suite_sort_key(suite: str) -> tuple[int, str]:
    if not suite:
        return (99, "")
    return (SUITE_ORDER.get(suite, 50), suite)


def _topic_sort_key(stem: str) -> tuple[int, int, str]:
    if stem in TOPIC_ORDER:
        return (0, TOPIC_ORDER[stem], stem)
    return (1, int("_vs_" in stem), stem)


def _collect_ordered_cases(
    *,
    mode_filter: str | None,
    only_filter: str | None,
) -> list[_CaseSpec]:
    grouped_files: list[tuple[tuple[tuple[int, str], tuple[int, int, str]], Path]] = []
    for path in CASES_DIR.rglob("*.toml"):
        rel = path.relative_to(CASES_DIR)
        suite = rel.parent.as_posix() if rel.parent != Path(".") else ""
        key = (_suite_sort_key(suite), _topic_sort_key(path.stem))
        grouped_files.append((key, path))

    grouped_files.sort(key=lambda item: item[0])
    specs: list[_CaseSpec] = []

    for _, path in grouped_files:
        rel_no_ext = path.relative_to(CASES_DIR).with_suffix("")
        suite = path.parent.name if path.parent != CASES_DIR else ""
        group_label = f"{suite} / {path.stem}" if suite else path.stem
        path_tags = set(rel_no_ext.parts) | {rel_no_ext.as_posix()}

        raw_cases = tomllib.loads(path.read_text(encoding="utf-8")).get("case", [])
        game_first_seen: dict[str, int] = {}
        indexed_cases: list[tuple[tuple[int, int, int, int], _CaseSpec]] = []

        for idx, case in enumerate(raw_cases):
            if not any(
                case.get(k) for k in ("expect", "forbid", "class", "bishop_type", "knight_type")
            ):
                continue
            mode = "position" if "fen" in case else "game"
            tags = frozenset(
                t for t in (set(case.get("tags", ())) | path_tags | {case.get("detector", "")}) if t
            )
            if (mode_filter and mode != mode_filter) or (only_filter and only_filter not in tags):
                continue

            if mode == "position":
                order_key = (0, 0, 0, idx)
            else:
                gid = str(case.get("game", ""))
                g_ord = game_first_seen.setdefault(gid, len(game_first_seen))
                order_key = (1, g_ord, int(case.get("ply", 0)), idx)

            indexed_cases.append(
                (
                    order_key,
                    _CaseSpec(
                        suite=suite,
                        file_stem=path.stem,
                        group_label=group_label,
                        mode=mode,
                        tags=tags,
                        case=case,
                    ),
                )
            )

        indexed_cases.sort(key=lambda item: item[0])
        specs.extend(spec for _, spec in indexed_cases)

    return specs


def _match_note(note: object, exp: str | dict) -> bool:
    if isinstance(exp, str):
        return getattr(note, "code", None) == exp
    if getattr(note, "code", None) != exp["code"]:
        return False
    if "impact" in exp and str(getattr(note, "impact", "")) != exp["impact"]:
        return False
    details = getattr(note, "details", None) or {}
    return all(details.get(k) == v for k, v in exp.items() if k not in ("code", "impact"))


def _match_serialized_note(note: dict, exp: str | dict) -> bool:
    if isinstance(exp, str):
        return note.get("code") == exp
    if note.get("code") != exp["code"]:
        return False
    if "impact" in exp and note.get("impact") != exp["impact"]:
        return False
    details = note.get("details") or {}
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
    if cls is not None:
        actual["classification"] = cls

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


def _build_target_label(case: dict, mem_cache: dict) -> str:
    if "fen" in case:
        moves = case.get("moves", "").strip()
        return f"FEN · {moves}" if moves else "FEN"

    gid = str(case.get("game", ""))
    short_game = Path(gid).name
    ply = int(case.get("ply", 0))
    payload = mem_cache.get(gid)
    if payload and 1 <= ply <= len(payload.get("plies", ())):
        p = payload["plies"][ply - 1]
        sep = "." if p["is_white"] else "..."
        return f"{short_game} #{ply} ({p['move_number']}{sep}{p['san']})"
    return f"{short_game} #{ply}"


def _short_piece_key(key: str) -> str:
    if key.startswith("white_"):
        return f"w_{key.removeprefix('white_')}"
    if key.startswith("black_"):
        return f"b_{key.removeprefix('black_')}"
    return key


def _format_exp_item(exp: str | dict) -> str:
    if isinstance(exp, str):
        return f"+{exp}"
    code = exp["code"]
    extras = [f"{v}" for k, v in exp.items() if k != "code"]
    return f"+{code}[{','.join(extras)}]" if extras else f"+{code}"


def _format_checks_cell(row: _EvalRow, pal: _Palette, max_width: int) -> str:
    case = row.spec.case
    actual = row.actual
    tokens: list[tuple[str, bool]] = []

    if "bishop_type" in case:
        b_act = actual.get("bishop_type", {})
        for key, want in case["bishop_type"].items():
            side, b_col = key.split("_", 1)
            got = b_act.get(side, {}).get(b_col)
            allowed = [want] if isinstance(want, str) else list(want)
            want_str = want if isinstance(want, str) else "|".join(str(x) for x in want)
            tokens.append((f"{_short_piece_key(key)}={want_str}", got in allowed))

    if "knight_type" in case:
        k_act = actual.get("knight_type", {})
        for key, want in case["knight_type"].items():
            side, sq = key.split("_", 1)
            got = k_act.get(side, {}).get(sq)
            allowed = [want] if isinstance(want, str) else list(want)
            want_str = want if isinstance(want, str) else "|".join(str(x) for x in want)
            tokens.append((f"{_short_piece_key(key)}={want_str}", got in allowed))

    notes = actual.get("notes", ())
    actual_codes = {n.get("code") for n in notes}

    for exp in case.get("expect", ()):
        matched = any(_match_serialized_note(n, exp) for n in notes)
        tokens.append((_format_exp_item(exp), matched))

    for bad in case.get("forbid", ()):
        tokens.append((f"!{bad}", bad not in actual_codes))

    if allowed_cls := case.get("class"):
        cls = actual.get("classification")
        cls_str = "|".join(str(x) for x in allowed_cls)
        tokens.append((f"cls={cls_str}", cls in allowed_cls))

    parts: list[str] = []
    used = 0
    for idx, (plain, passed) in enumerate(tokens):
        sep = ", " if idx > 0 else ""
        if max_width > 8 and used + len(sep) + len(plain) > max_width:
            remain = max(0, max_width - used - len(sep))
            if remain >= 4:
                clipped = _truncate(plain, remain)
                styled = pal.green(clipped) if passed else pal.red(clipped)
                parts.append(f"{pal.dim(sep)}{styled}")
            elif not parts:
                clipped = _truncate(plain, max_width)
                parts.append(pal.green(clipped) if passed else pal.red(clipped))
            else:
                parts.append(pal.dim(" …"))
            break
        styled = pal.green(plain) if passed else pal.red(plain)
        parts.append(f"{pal.dim(sep)}{styled}" if sep else styled)
        used += len(sep) + len(plain)

    return "".join(parts)


def _format_actual_summary(row: _EvalRow, pal: _Palette) -> str:
    actual = row.actual
    if "bishop_type" in actual or "knight_type" in actual:
        pieces: list[str] = []
        for side_short, side in (("w", "white"), ("b", "black")):
            for b_col, bt in (actual.get("bishop_type", {}).get(side) or {}).items():
                pieces.append(f"{side_short}_{b_col}={bt}")
            for sq, kt in (actual.get("knight_type", {}).get(side) or {}).items():
                pieces.append(f"{side_short}_{sq}={kt}")
        return pal.yellow(", ".join(pieces)) if pieces else pal.dim("—")

    notes = actual.get("notes", ())
    if not notes:
        return pal.dim("—")
    formatted: list[str] = []
    for n in notes:
        imp = n.get("impact", "")
        sign = "+" if imp == "positive" else ("-" if imp == "negative" else "·")
        code = str(n.get("code", ""))
        det = n.get("details") or {}
        det_str = "(" + ", ".join(f"{k}={v}" for k, v in det.items()) + ")" if det else ""
        token = f"{code}{det_str} [{sign}]"
        if imp == "positive":
            formatted.append(pal.green(token))
        elif imp == "negative":
            formatted.append(pal.red(token))
        else:
            formatted.append(pal.yellow(token))
    return ", ".join(formatted)


def _rate_style(pct: float, text: str, pal: _Palette, *, bold: bool = True) -> str:
    if pct >= 80.0:
        return pal.green(text, bold=bold)
    if pct >= 70.0:
        return pal.blue(text, bold=bold)
    if pct >= 50.0:
        return pal.yellow(text, bold=bold)
    return pal.red(text, bold=bold)


def _progress_bar(ok_n: int, all_n: int, pal: _Palette, width: int = 12) -> str:
    if all_n <= 0:
        return pal.dim("░" * width)
    pct = (ok_n / all_n) * 100.0
    filled = round((ok_n / all_n) * width)
    if 0 < ok_n < all_n:
        filled = min(width - 1, max(1, filled))
    good = _rate_style(pct, "█" * filled, pal, bold=False)
    rest = pal.dim("░" * (width - filled))
    return f"{good}{rest}"


def _print_benchmark_results(rows: list[_EvalRow], pal: _Palette) -> None:
    if not rows:
        print(pal.yellow("No matching benchmark cases found."))
        return

    term_w = shutil.get_terminal_size((132, 24)).columns
    id_w = min(38, max(7, max(len(r.spec.case["id"]) for r in rows)))
    tgt_w = min(32, max(6, max(len(r.target_label) for r in rows)))
    fixed_w = 2 + 6 + 2 + id_w + 2 + tgt_w + 2
    chk_w = max(32, term_w - fixed_w)

    sections: list[tuple[str, list[_EvalRow]]] = []
    by_group: dict[str, list[_EvalRow]] = {}
    for row in rows:
        lbl = row.spec.group_label
        if lbl not in by_group:
            bucket: list[_EvalRow] = []
            by_group[lbl] = bucket
            sections.append((lbl, bucket))
        by_group[lbl].append(row)

    total_cases = len(rows)
    banner = f"REASSESS BENCHMARK  ·  {total_cases} cases across {len(sections)} suites"
    print(pal.bold(pal.cyan(banner)))

    for group_label, group_rows in sections:
        ok_cnt = sum(int(r.ok) for r in group_rows)
        all_cnt = len(group_rows)
        pct = (ok_cnt / all_cnt * 100.0) if all_cnt else 0.0
        score_badge = _rate_style(pct, f"{ok_cnt}/{all_cnt} ({pct:.0f}%)", pal)
        print(f"\n{pal.cyan('▸', bold=True)} {pal.bold(group_label)}  {score_badge}")

        hdr = f"  {_pad('STATUS', 6)}  {_pad('CASE ID', id_w)}  {_pad('TARGET', tgt_w)}  CHECKS"
        rule = f"  {'─' * 6}  {'─' * id_w}  {'─' * tgt_w}  {'─' * min(chk_w, 38)}"
        print(pal.dim(hdr))
        print(pal.dim(rule))

        for r in group_rows:
            status = pal.green("✓ PASS", bold=True) if r.ok else pal.red("✗ FAIL", bold=True)
            cid_plain = _pad(r.spec.case["id"], id_w)
            cid = cid_plain if r.ok else pal.bold(cid_plain)
            tgt = pal.cyan(_pad(r.target_label, tgt_w)) if not r.ok else _pad(r.target_label, tgt_w)
            checks = _format_checks_cell(r, pal, chk_w)
            print(f"  {status}  {cid}  {tgt}  {checks}")

            if not r.ok:
                src = r.spec.case.get("source", "")
                desc = r.spec.case.get("desc", "")
                if desc or src:
                    meta = f"{desc}  ({src})" if (desc and src) else (desc or src)
                    print(f"          {pal.dim('desc   │')} {pal.dim(meta)}")
                for err in r.errors:
                    if err.startswith("ACTUAL   "):
                        continue
                    cleaned = re.sub(r"\s{2,}", " ", err.strip())
                    print(f"          {pal.dim('reason │')} {pal.red(cleaned)}")
                print(f"          {pal.dim('actual │')} {_format_actual_summary(r, pal)}")

    _print_summary_tables(rows, pal)


def _theme_for_stem(stem: str) -> str:
    return STEM_TO_THEME.get(stem, stem)


def _theme_sort_key(theme: str) -> tuple[int, str]:
    return (THEME_ORDER.get(theme, 50), theme)


def _format_summary_row(
    prefix_styled: str,
    label_text: str,
    label_width: int,
    ok_n: int,
    all_n: int,
    pal: _Palette,
    *,
    bold: bool = False,
) -> str:
    fail_n = all_n - ok_n
    pct = (ok_n / all_n * 100.0) if all_n else 0.0

    padded_lbl = _pad(label_text, label_width)
    styled_lbl = pal.bold(padded_lbl) if bold else padded_lbl
    pass_col = pal.green(_pad(str(ok_n), 4, align="right"), bold=bold)
    fail_col = (
        pal.red(_pad(str(fail_n), 4, align="right"), bold=True)
        if fail_n
        else pal.dim(_pad("0", 4, align="right"))
    )
    tot_plain = _pad(str(all_n), 5, align="right")
    tot_col = pal.bold(tot_plain) if bold else tot_plain
    rate_col = _rate_style(pct, _pad(f"{pct:.1f}%", 7, align="right"), pal)
    bar = _progress_bar(ok_n, all_n, pal)
    return f"  {prefix_styled}{styled_lbl}  {pass_col}  {fail_col}  {tot_col}  {rate_col}  {bar}"


def _print_summary_tables(rows: list[_EvalRow], pal: _Palette) -> None:
    imbalance_rows = [r for r in rows if r.spec.suite != "full_games"]
    full_game_rows = [r for r in rows if r.spec.suite == "full_games"]

    # Build hierarchy: theme -> suite -> file_stem -> rows
    by_theme: dict[str, dict[str, dict[str, list[_EvalRow]]]] = {}
    for r in imbalance_rows:
        theme = _theme_for_stem(r.spec.file_stem)
        suite = r.spec.suite or "other"
        theme_bucket = by_theme.setdefault(theme, {})
        suite_bucket = theme_bucket.setdefault(suite, {})
        suite_bucket.setdefault(r.spec.file_stem, []).append(r)

    by_game: dict[str, list[_EvalRow]] = {}
    for r in full_game_rows:
        by_game.setdefault(r.spec.file_stem, []).append(r)

    # Compute unified label column width so both tables align vertically
    candidate_widths = [len("TOTAL (imbalances)"), len("TOTAL (full_games)")]
    for theme, suites in by_theme.items():
        candidate_widths.append(len(theme))
        for suite, stems in suites.items():
            candidate_widths.append(5 + len(suite))
            for stem in stems:
                candidate_widths.append(8 + len(stem))
    for game_stem in by_game:
        candidate_widths.append(len(game_stem))

    grp_w = min(44, max(candidate_widths))
    s_rule = f"  {'─' * grp_w}  {'─' * 4}  {'─' * 4}  {'─' * 5}  {'─' * 7}  {'─' * 12}"

    if imbalance_rows:
        print(f"\n{pal.bold('Summary')}")
        s_hdr = (
            f"  {_pad('TOPIC', grp_w)}  "
            f"{_pad('PASS', 4, align='right')}  "
            f"{_pad('FAIL', 4, align='right')}  "
            f"{_pad('TOTAL', 5, align='right')}  "
            f"{_pad('RATE', 7, align='right')}  "
            f"PROGRESS"
        )
        print(pal.dim(s_hdr))
        print(pal.dim(s_rule))

        for theme in sorted(by_theme, key=_theme_sort_key):
            suites = by_theme[theme]
            theme_all_rows = [r for stems in suites.values() for rs in stems.values() for r in rs]
            print(
                _format_summary_row(
                    "",
                    theme,
                    grp_w,
                    sum(int(r.ok) for r in theme_all_rows),
                    len(theme_all_rows),
                    pal,
                    bold=True,
                )
            )

            ordered_suites = sorted(suites, key=_suite_sort_key)
            for s_idx, suite in enumerate(ordered_suites):
                is_last_suite = s_idx == len(ordered_suites) - 1
                stems = suites[suite]
                suite_all_rows = [r for rs in stems.values() for r in rs]
                s_branch = "└─ " if is_last_suite else "├─ "
                print(
                    _format_summary_row(
                        pal.dim(f"  {s_branch}"),
                        suite,
                        grp_w - 5,
                        sum(int(r.ok) for r in suite_all_rows),
                        len(suite_all_rows),
                        pal,
                    )
                )

                ordered_stems = sorted(stems, key=_topic_sort_key)
                cont = "   " if is_last_suite else "│  "
                for m_idx, stem in enumerate(ordered_stems):
                    is_last_stem = m_idx == len(ordered_stems) - 1
                    m_branch = "└─ " if is_last_stem else "├─ "
                    m_rows = stems[stem]
                    print(
                        _format_summary_row(
                            pal.dim(f"  {cont}{m_branch}"),
                            stem,
                            grp_w - 8,
                            sum(int(r.ok) for r in m_rows),
                            len(m_rows),
                            pal,
                        )
                    )

        print(pal.dim(s_rule))
        print(
            _format_summary_row(
                "",
                "TOTAL (imbalances)",
                grp_w,
                sum(int(r.ok) for r in imbalance_rows),
                len(imbalance_rows),
                pal,
                bold=True,
            )
        )

    if full_game_rows:
        print(f"\n{pal.bold('Full Games')}")
        fg_hdr = (
            f"  {_pad('GAME', grp_w)}  "
            f"{_pad('PASS', 4, align='right')}  "
            f"{_pad('FAIL', 4, align='right')}  "
            f"{_pad('TOTAL', 5, align='right')}  "
            f"{_pad('RATE', 7, align='right')}  "
            f"PROGRESS"
        )
        print(pal.dim(fg_hdr))
        print(pal.dim(s_rule))

        for game_stem in sorted(by_game):
            g_rows = by_game[game_stem]
            print(
                _format_summary_row(
                    "",
                    game_stem,
                    grp_w,
                    sum(int(r.ok) for r in g_rows),
                    len(g_rows),
                    pal,
                )
            )

        print(pal.dim(s_rule))
        print(
            _format_summary_row(
                "",
                "TOTAL (full_games)",
                grp_w,
                sum(int(r.ok) for r in full_game_rows),
                len(full_game_rows),
                pal,
                bold=True,
            )
        )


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
    game_id: str,
    depth: int,
    move_spec: str | None,
    notes_only: bool,
    pal: _Palette,
    *,
    auto_sf: bool,
    no_sf: bool,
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
        cls = p["classification"]
        if cls in ("blunder", "mistake"):
            cls_col = pal.red(cls)
        elif cls == "inaccuracy":
            cls_col = pal.yellow(cls)
        else:
            cls_col = pal.dim(cls)
        move_lbl = f"{p['move_number']}{sep}{p['san']:<7s}"
        ply_lbl = f"ply {p['ply_number']:3d}"
        eval_lbl = f"{p['eval_text']:>6s}"
        print(f"{pal.dim(ply_lbl)} │ {pal.bold(move_lbl)} │ eval={pal.cyan(eval_lbl)} │ {cls_col}")
        for n in notes:
            det = f" {pal.dim(str(n['details']))}" if n.get("details") else ""
            imp = n["impact"]
            code_col = (
                pal.green(n["code"])
                if imp == "positive"
                else (pal.red(n["code"]) if imp == "negative" else pal.yellow(n["code"]))
            )
            cat_col = pal.dim(f"[{n['category']}]")
            print(f"         {cat_col} {code_col} ({imp}){det}")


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


def _print_stats(stats: dict, pal: _Palette, baseline: dict | None = None) -> None:
    title = f"Analyzer Stats ({stats['games']} games, {stats['plies']} plies)"
    print(pal.bold(pal.cyan(title)))
    bad_tot = stats["bad_total"]
    bad_exp = stats["bad_explained"]
    cov = (bad_exp / bad_tot * 100) if bad_tot else 0.0
    cov_col = _rate_style(cov, f"{bad_exp}/{bad_tot} ({cov:.1f}%)", pal)
    print(f"  Bad moves covered: {cov_col}")

    print(f"\n  {pal.bold('Note codes:')}")
    base_codes = baseline.get("codes", {}) if baseline else {}
    all_codes = sorted(
        set(stats["codes"]) | set(base_codes), key=lambda c: (-stats["codes"].get(c, 0), c)
    )
    for code in all_codes:
        cur = stats["codes"].get(code, 0)
        if baseline:
            diff = cur - base_codes.get(c := code, 0)
            delta = (
                pal.green(f" ({diff:+d})")
                if diff > 0
                else (pal.red(f" ({diff:+d})") if diff < 0 else "")
            )
            print(f"    {c:28s} {cur:4d}{delta}")
        else:
            print(f"    {code:28s} {cur:4d}")

    print(f"\n  {pal.bold('Classifications:')}")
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
    p.add_argument("--no-color", action="store_true", help="Disable ANSI colors in CLI output")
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
    pal = _make_palette(args.no_color)

    if args.view:
        _serve_view(args.depth, args.port)
        return

    if args.inspect:
        _inspect_game(
            args.inspect,
            args.depth,
            args.move,
            args.notes_only,
            pal,
            auto_sf=args.yes,
            no_sf=args.no_sf,
        )
        return

    if args.stats or args.save_baseline or args.diff:
        stats = _collect_stats(args.depth, auto_sf=args.yes, no_sf=args.no_sf)
        baseline = (
            json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
            if args.diff and BASELINE_PATH.exists()
            else None
        )
        _print_stats(stats, pal, baseline)
        if args.save_baseline:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            BASELINE_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
            print(f"\n{pal.dim(f'Baseline saved -> {BASELINE_PATH}')}")
        return

    ordered_specs = _collect_ordered_cases(mode_filter=args.mode, only_filter=args.only)
    mem_cache: dict = {}
    evaluated_rows: list[_EvalRow] = []
    report_items: list[dict] = []

    for spec in ordered_specs:
        case = spec.case
        ok, errs, actual = _eval_case(
            case, args.depth, mem_cache, auto_sf=args.yes, no_sf=args.no_sf
        )
        target_label = _build_target_label(case, mem_cache)
        evaluated_rows.append(
            _EvalRow(
                spec=spec,
                ok=ok,
                errors=errs,
                actual=actual,
                target_label=target_label,
            )
        )
        report_items.append(
            {
                "id": case["id"],
                "file": spec.file_stem,
                "suite": spec.suite,
                "mode": spec.mode,
                "tags": sorted(spec.tags),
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

    _print_benchmark_results(evaluated_rows, pal)

    if not args.no_save_report:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps({"items": report_items, "games": mem_cache}, indent=2), encoding="utf-8"
        )
        print(f"\n{pal.dim(f'Report saved -> {REPORT_PATH}')}")


if __name__ == "__main__":
    main()
