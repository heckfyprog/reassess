# Credits

Reassess is built with the help of the following engines, models, libraries, and chess resources.

## Engines & Models

- **Stockfish** (`GPL-3.0`) — Objective chess engine evaluation and principal variations. [stockfishchess.org](https://stockfishchess.org/)
- **Stockfish.js 19** (`GPL-3.0`) — Single-threaded WebAssembly build (`stockfish-19-lite-single`) vendored for browser-side evaluation, by Chess.com, LLC ([nmrugg/stockfish.js](https://github.com/nmrugg/stockfish.js)), with NNUE network by Chris Bao (`sscg13`).
- **Maia-3** (`AGPL-3.0`) — Human move prediction model (`CSSLab/maia3`, `maia3-5m`).

## Theory & References

- **Jeremy Silman** — Imbalance framework that inspired the positional detectors.
- **Win-percentage formula** — Logistic centipawn-to-win-probability conversion (`-0.00368208`).

## Core Libraries

- **python-chess** (`GPL-3.0+`) — PGN parsing, board logic, and UCI engine communication.
- **FastAPI** (`MIT`), **Starlette** (`BSD-3-Clause`), **Uvicorn** (`BSD-3-Clause`), **Pydantic** (`MIT`) — Web backend.

## Assets

- **Chess pieces (`cburnett`)** — by Colin M. L. Burnett, via Wikimedia Commons (`Category:SVG chess pieces`). Multi-licensed under GPL-2.0+ / CC BY-SA 3.0 / GFDL.

## License

Reassess is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](../LICENSE) for details.