# Architecture

Reassess analyzes a chess game as a pipeline of independent layers over a shared immutable `GameRecord`.

## Pipeline

```text
PGN
 │
 ▼
games.py ──▶ GameRecord (headers + tuple[Ply, ...])
                │
                ├──▶ engines/stockfish.py ──▶ StockfishLayer (server UCI or precomputed WASM evals)
                ├──▶ engines/maia.py      ──▶ MaiaLayer (refutation_prob, on candidate mistakes)
                │         └─ engines/scoring.py ──▶ practical_loss, MoveClass
                ├──▶ tactics/analyzer.py  ──▶ TacticalLayer (material, motifs, refutation notes)
                └──▶ strategy/analyzer.py ──▶ StrategyLayer (imbalance notes across exchange windows)
                │
                ▼
            pipeline.py  ──▶ analyze_game(): merges layers per ply into PlyAnalysis
                │
                ▼
          GameAnalysis ──▶ contracts.py (serialize_game_analysis, JSON schema)
                              ├─▶ cli.py (JSON; text prints GameAnalysis)
                              └─▶ web/ (app.py, presenter.py, browser UI)
```

In the web app, `POST /api/parse` returns the game's FEN sequence first. The browser evaluates positions locally in a Web Worker using single-threaded Stockfish 19 WASM (`static/js/stockfish.js`), streams evals to the chart (`eval-chart.js`), and sends `client_evals` to `POST /api/analyze`, where `engines/stockfish.py` converts them into a `StockfishLayer` via `build_stockfish_layer()` (falling back to server-side Stockfish if WASM fails).

## Modules

* `games.py` — PGN parsing into frozen `GameRecord` / `GameHeaders` / `Ply` dataclasses with `fen_before` and `fen_after` on every ply.
* `engines/` — engine-backed layers:
  * `stockfish.py` — single-process UCI wrapper (`analyze_stockfish`) and `build_stockfish_layer()` for precomputed/browser `PositionEval` inputs; computes centipawn/win% loss, `refuting_moves` and `best_pv`.
  * `maia.py` — `maia3-5m` inference; probability that a human opponent finds the refutation. Optional dependency (`uv sync --extra ml`); skipped if PyTorch is unavailable.
  * `models.py` — `PositionEval`, `StockfishLayer`, `MaiaLayer`, `MoveClass`, `DEFAULT_ELO`.
  * `scoring.py` — Maia weight by rating, `calc_practical_loss`, `classify_move`.
* `tactics/` — pure `python-chess` tactical analysis: `analyzer.py` (`analyze_tactics`), `material.py`, `motifs.py` (`analyze_motifs`: checkmate/mate threats, forks, discovered/double checks, pins), `refutation.py` (`allows_*` material and motif notes along `best_pv` for bad moves), `models.py` (`TacticalNote`, `TacticalLayer`).
* `strategy/` — positional analysis:
  * `context.py` — `BoardContext` / `SideContext` (center openness, game phase, open/half-open files, attack maps, king zones, outpost helpers).
  * `analyzer.py` — `analyze_strategy`, runs `DETECTORS` across capture/exchange windows.
  * `imbalances/minor_pieces/` — `bishops.py`, `knights.py`, `trades.py`, `_common.py`.
  * `imbalances/pawns.py` — passed, doubled, isolated, backward pawns, and pawn islands.
  * `models.py` — `ImbalanceNote`, `StrategyLayer`.
* `commentary/` — human-readable comments (`models.py`: `MoveComment`); not wired into the pipeline yet.
* `pipeline.py` — `analyze_game()`: runs all layers (or uses `precomputed_sf`), computes `practical_loss`, classifies moves, and passes `best_pv` and inaccuracy/mistake/blunder plies to the tactics layer for refutation notes. Defines `PlyAnalysis` and `GameAnalysis`.
* `contracts.py` — output contract: `serialize_game_analysis` (`SCHEMA_VERSION`), eval/clock formatting, UCI→SAN helpers. Re-exported from the package root and shared by `cli.py` (JSON output), `web/`, and the separate `reassess-evals` repo.
* `cli.py` — command-line interface supporting text and JSON output.
* `web/` — FastAPI server (`app.py`, `config.py`), `presenter.py` (re-exports `contracts.py`), vanilla ES module browser UI in `static/` (`index.html`, `js/` including `stockfish.js` and `eval-chart.js`, `css/`, `pieces/`, `vendor/stockfish/`), and an optional dev inspector in `dev/` (`/dev`, enabled via `REASSESS_DEV=1`).

## Design Notes

* **No cross-layer coupling:** `engines`, `tactics` and `strategy` don't import each other; only `pipeline.py` combines them (tactics receives `best_pv` and `bad_plies` as plain data).
* **Testability:** unit tests mock `engines/stockfish.py` and `engines/maia.py`, so CI runs without engine binaries or PyTorch.
* **Single output contract:** `contracts.py` defines the versioned JSON schema shared by `cli.py` (JSON output), `web/`, and the separate `reassess-evals` repo.
* **Web app & engine isolation:** the web UI is a thin layer over the core; keeping Stockfish isolated allows browser WASM evaluation to feed `precomputed_sf` into `pipeline.py` while reusing Maia, tactics and strategy on the backend (with server-side Stockfish as fallback).
