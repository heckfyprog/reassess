# Decisions

- **AGPL-3.0 license** — `CSSLab/maia3` is AGPL-3.0, and Stockfish/`chessground` (GPL-3.0) are compatible with it.
- **Independent layers** — Stockfish, Maia-3, and imbalance detectors run separately over `GameRecord` and get merged in `engine.py`. Makes testing without binaries/PyTorch easy and keeps Stockfish swappable for WASM later.
- **Maia-3 (`maia3-5m`) only on candidate mistakes** — queried only when `win_loss >= 3.0%` so CPU inference stays fast without a GPU.
- **Human-aware scoring** — `practical_loss` blends Stockfish `win_loss` with Maia's `refutation_prob` at the opponent's rating, filtering out engine-only nitpicks.
- **Same-square capture windows** — `imbalances/pipeline.py` groups consecutive captures on the same square before running detectors, avoiding false alerts on normal recaptures.