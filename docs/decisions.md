# Decisions

- **AGPL-3.0 license** — `CSSLab/maia3` is AGPL-3.0, and Stockfish / `stockfish.js` (`GPL-3.0`) are compatible with it.
- **Independent layers** — Engines (Stockfish, Maia-3), tactics and strategy run separately over `GameRecord` and get merged in `pipeline.py`. Makes testing without binaries/PyTorch easy and lets browser WASM evals plug in via `precomputed_sf`.
- **Maia-3 (`maia3-5m`) only on candidate mistakes** — queried only on plies with refuting moves (`win_loss >= 1.0%`) so CPU inference stays fast without a GPU.
- **Human-aware scoring** — `practical_loss` blends Stockfish `win_loss` with Maia's `refutation_prob` at the opponent's rating, filtering out engine-only nitpicks.
- **Tactics vs. strategy split** — concrete events (material, motifs, refutations) live in `tactics/`, long-term Silman imbalances in `strategy/`; each layer produces its own notes and the pipeline only merges them.
- **Shared `BoardContext` & exchange windows** — `strategy/context.py` precomputes board geometry/attacks/phase once per ply, and `strategy/analyzer.py` evaluates imbalances across same-square capture sequences to avoid mid-exchange false positives.
- **Vanilla ES modules + single-threaded Stockfish WASM** — the web UI uses zero-build ES modules (`web/static/`) and `stockfish-19-lite-single` in a Web Worker, avoiding a frontend build step and `COOP`/`COEP` header requirements, with automatic fallback to server-side Stockfish.
- **Versioned output contract** — `contracts.py` serializes `GameAnalysis` into a versioned JSON schema for the web UI and `evals/` (`cli.py` currently dumps raw `asdict(GameAnalysis)`).