# Reassess

A human-aware chess game analyzer that explains *why* a move is a mistake — combining **Stockfish**, **Maia-3**, and **Jeremy Silman's imbalances**.

> **Status:** Core CLI engine and local web UI are implemented; remaining imbalance detectors are in progress — see [TODO.md](TODO.md).

## How It Works

Instead of flagging every minor engine drop as a blunder, Reassess runs a three-layer pipeline:

1. **Stockfish** — computes objective evaluation, centipawn/win% loss, and refutation lines (`MultiPV`).
2. **Maia-3** — estimates the probability that a human opponent at that rating will actually find the refutation, filtering out engine-only nitpicks into practical move classifications (`great`, `good`, `inaccuracy`, `mistake`, `blunder`).
3. **Imbalance Detectors** — analyzes positional shifts before and after each move (and along refutation lines) using pure `python-chess` logic.
   - Currently implemented: **Material**, **Minor Pieces** (bishop pair, good/bad/active bishops, knight outposts, minor piece trades).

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