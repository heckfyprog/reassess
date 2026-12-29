# Roadmap & TODO

## Phase 1: Core Engine & CLI
- [x] PGN parser and game data models
- [x] Stockfish evaluation layer
- [x] Maia-3 integration for human-aware blunder scoring
- [x] Imbalance detector: **Material**
- [x] Imbalance detector: **Minor Pieces**
- [x] CLI with text and JSON output
- [x] Unit test suite (engine, imbalances, CLI)
- [x] Docs

## Phase 2: Web App Skeleton & Pawn Structure
- [x] FastAPI backend
- [x] Browser frontend (vanilla ES modules)
- [ ] Imbalance detector: **Pawn Structure** (basic pawn features implemented; structure classification and tests/evals pending)

## Phase 3: Client-Side Stockfish & Positional Analysis
- [x] Browser Stockfish (single-threaded Stockfish 19 WASM Web Worker, with server fallback)
- [x] Evaluation graph and critical moments highlighting
- [ ] Imbalance detector: **Space**
- [ ] Imbalance detector: **Key Files & Squares**
- [ ] Human-readable commentary layer

## Phase 4: Public MVP
- [ ] Imbalance detector: **King Safety**
- [ ] Calibration and false-positive cleanup on real games
- [ ] Public web deployment (no login)

## Phase 5: User Accounts & Imbalance Coverage
- [ ] Lichess OAuth2
- [ ] Saved analysis (SQLite)
- [ ] Rate limiting
- [ ] Imbalance detector: **Development**
- [ ] Imbalance detector: **Initiative**

## Phase 6: Release Polish
- [ ] Accuracy validation across real games (target: >= 70%)
- [ ] Security review and database backup/restore testing
- [ ] Green CI pipeline and complete `README.md`