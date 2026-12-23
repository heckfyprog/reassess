# Reassess

A human-aware chess game analyzer that explains *why* a move is a mistake — combining **Stockfish**, **Maia-3**, and **Jeremy Silman's imbalances**.

> **Status:** Core CLI and local web UI are implemented; pawn structure and other imbalance detectors are in progress — see [TODO.md](TODO.md).

## How It Works

Instead of flagging every minor engine drop as a blunder, Reassess runs a layered pipeline:

1. **Engines** (`engines/`) — **Stockfish** computes objective evaluation, centipawn/win% loss and refutation lines (`MultiPV`); **Maia-3** estimates the probability that a human opponent at that rating will actually find the refutation. `scoring.py` blends both into a `practical_loss` and classifies moves (`great`, `good`, `forced`, `inaccuracy`, `mistake`, `blunder`).
2. **Tactics** (`tactics/`) — pure `python-chess` analysis of concrete events: **Material** changes and **refutation notes** (what a bad move allows along the engine's best line).
3. **Strategy** (`strategy/`) — Silman-style **imbalance detectors** comparing the position before and after each move.
   - Implemented: **Minor Pieces** (bishop pair, good/bad/active bishops, knight outposts, minor piece trades).
   - Stub: **Pawn Structure** (wired in, no detections yet).

`pipeline.py` merges all layers into a `GameAnalysis`, and `contracts.py` serializes it into the JSON schema shared by the CLI and the web UI.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- [Stockfish](https://stockfishchess.org/) binary available in `PATH` (or via `STOCKFISH_PATH`)

## Installation

```bash
git clone https://github.com/heckfyprog/reassess.git
cd reassess
uv sync
```

For Maia-3 neural network scoring (optional, falls back gracefully if not installed):

```bash
uv sync --extra ml
```

## Usage

Analyze a PGN file from the command line:

```bash
# Human-readable text output
uv run reassess path/to/game.pgn

# JSON output with custom Stockfish depth
uv run reassess path/to/game.pgn -f json --depth 12
```

Or start the local web UI (defaults to `http://127.0.0.1:8000`, configurable via `HOST` and `WEB_PORT`):

```bash
uv run reassess-web
```

## Development

Run linter, type checker, and unit tests (no Stockfish binary or Maia weights required for tests):

```bash
./scripts/check.sh
```


## License

Licensed under the [GNU Affero General Public License v3.0 (AGPL-3.0)](LICENSE).