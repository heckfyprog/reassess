# Architecture

Reassess analyzes a chess game as a pipeline of independent layers over a shared immutable `GameRecord`.

## Pipeline

```text
PGN
 │
 ▼
games.py ──▶ GameRecord (headers + tuple[Ply, ...])
                │
                ├──▶ engines/stockfish.py ──▶ StockfishLayer (evals, cp_loss, win_loss, best_pv)
                ├──▶ engines/maia.py      ──▶ MaiaLayer (refutation_prob, on candidate mistakes)
                │         └─ engines/scoring.py ──▶ practical_loss, MoveClass
                ├──▶ tactics/analyzer.py  ──▶ TacticalLayer (material notes, refutation notes)
                └──▶ strategy/analyzer.py ──▶ StrategyLayer (imbalance notes, before vs. after)
                │
                ▼
            pipeline.py  ──▶ analyze_game(): merges layers per ply into PlyAnalysis
                │
                ▼
          GameAnalysis ──▶ contracts.py (serialize_game_analysis, JSON schema)
                              ├─▶ cli.py (text / JSON)
                              └─▶ web/ (app.py, presenter.py, browser UI)
```

## Modules

* `games.py` — PGN parsing into frozen `GameRecord` / `GameHeaders` / `Ply` dataclasses with `fen_before` and `fen_after` on every ply.
* `engines/` — engine-backed layers:
  * `stockfish.py` — single-process UCI wrapper; computes centipawn/win% loss, `refuting_moves` and `best_pv`.
  * `maia.py` — `maia3-5m` inference; probability that a human opponent finds the refutation. Optional dependency (`uv sync --extra ml`); skipped if PyTorch is unavailable.
  * `models.py` — `StockfishLayer`, `MaiaLayer`, `MoveClass`, `DEFAULT_ELO`.
  * `scoring.py` — Maia weight by rating, `calc_practical_loss`, `classify_move`.
* `tactics/` — pure `python-chess` tactical analysis: `analyzer.py` (`analyze_tactics`), `material.py`, `refutation.py` (`allows_*` notes along `best_pv` for bad moves), `models.py` (`TacticalNote`, `TacticalLayer`), `motifs.py` (placeholder).
* `strategy/` — positional analysis: `analyzer.py` (`analyze_strategy`, runs `DETECTORS` on before/after boards), `imbalances/minor_pieces.py`, `imbalances/pawns.py` (stub), `models.py` (`ImbalanceNote`, `StrategyLayer`).
* `commentary/` — human-readable comments (`MoveComment`); not wired in yet.
* `pipeline.py` — `analyze_game()`: runs all layers, computes `practical_loss`, classifies moves, and passes the inaccuracy/mistake/blunder plies to the tactics layer for refutation notes. Defines `PlyAnalysis` and `GameAnalysis`.
* `contracts.py` — output contract: `serialize_game_analysis` (`SCHEMA_VERSION`), eval/clock formatting, UCI→SAN helpers. Re-exported from the package root.
* `cli.py` — command-line interface supporting text and JSON output.
* `web/` — FastAPI server (`app.py`, `config.py`), thin JSON `presenter.py`, and vanilla ES module browser UI in `static/` (`index.html`, `js/`, `css/`, `pieces/`).

## Design Notes

* **No cross-layer coupling:** `engines`, `tactics` and `strategy` don't import each other; only `pipeline.py` combines them (tactics receives `best_pv` and `bad_plies` as plain data).
* **Testability:** unit tests mock `engines/stockfish.py` and `engines/maia.py`, so CI runs without engine binaries or PyTorch.
* **Single output contract:** CLI and web share `contracts.py`, so the JSON schema is defined in one place.
* **Web app & engine isolation:** the web UI is a thin layer over the core; keeping Stockfish isolated makes it straightforward to move engine evaluation to browser WASM while reusing Maia, tactics and strategy on the backend.
