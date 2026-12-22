# Architecture

Reassess analyzes a chess game as a pipeline of independent layers over a shared immutable `GameRecord`.

## Pipeline

```text
PGN
 │
 ▼
games.py ──▶ GameRecord (headers + tuple[Ply, ...])
                │
                ├──▶ stockfish.py   ──▶ evals, cp_loss, win_loss, best_pv
                ├──▶ maia.py        ──▶ refutation_prob (on candidate mistakes)
                └──▶ imbalances/    ──▶ positional shifts (before vs. after)
                │
                ▼
            engine.py               ──▶ merges layers, computes practical_loss,
                │                       classifies moves, runs refutation_notes
                ▼
          GameAnalysis              ──┬─▶ cli.py (text / JSON)
                                      └─▶ web/ (app.py, presenter.py, browser UI)
```

## Modules

* `models.py` — frozen `slots=True` dataclasses (`GameRecord`, `Ply`, `StockfishLayer`, `MaiaLayer`, `ImbalanceNote`, `GameAnalysis`).
* `games.py` — PGN parsing into `GameRecord` with `fen_before` and `fen_after` on every ply.
* `stockfish.py` — single-process UCI wrapper; computes centipawn/win% loss and extracts `best_pv`.
* `maia.py` — `maia3-5m` inference; estimates the probability that a human opponent at that rating finds the refutation. Optional dependency (gracefully skipped if PyTorch is unavailable).
* `imbalances/` — pure `python-chess` detectors (`material.py`, `minor_pieces.py`, etc.) orchestrated by `pipeline.py`, which groups same-square capture windows before diffing board states.
* `engine.py` — merges all layers, calculates human-aware `practical_loss`, classifies moves, and runs imbalance detectors along `best_pv` on mistakes to populate `refutation_notes`.
* `cli.py` — command-line interface supporting text and JSON output.
* `web/` — FastAPI server (`app.py`, `config.py`), JSON presenter (`presenter.py`), and vanilla ES module browser UI in `static/` (`index.html`, `js/`, `css/`, `pieces/`).

## Design Notes

* **No cross-layer coupling:** layers don't import each other; `engine.py` passes plain data between them.
* **Testability:** unit tests mock `stockfish.py` and `maia.py`, so CI runs without engine binaries or PyTorch.
* **Web app & engine isolation:** the web UI is a thin FastAPI + vanilla ES modules layer over the core, while keeping Stockfish isolated makes it straightforward to move engine evaluation to browser WASM while reusing `maia.py` and `imbalances/` on the backend.