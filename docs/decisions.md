# Decisions

- **AGPL-3.0 license** — `CSSLab/maia3` is AGPL-3.0, and Stockfish/`chessground` (GPL-3.0) are compatible with it.
- **Independent layers** — Engines (Stockfish, Maia-3), tactics and strategy run separately over `GameRecord` and get merged in `pipeline.py`. Makes testing without binaries/PyTorch easy and keeps Stockfish swappable for WASM later.
- **Maia-3 (`maia3-5m`) only on candidate mistakes** — queried only when `win_loss >= 3.0%` so CPU inference stays fast without a GPU.
- **Human-aware scoring** — `practical_loss` blends Stockfish `win_loss` with Maia's `refutation_prob` at the opponent's rating, filtering out engine-only nitpicks.
- **Tactics vs. strategy split** — concrete events (material, refutations) live in `tactics/`, long-term Silman imbalances in `strategy/`; each layer produces its own notes and the pipeline only merges them.
- **Shared output contract** — `contracts.py` serializes `GameAnalysis` once for both the CLI and the web UI.