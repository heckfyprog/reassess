import os
from pathlib import Path
from typing import Any

import chess.engine
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from reassess.engine import analyze_game
from reassess.games import import_game_from_pgn_text, to_record_game
from web.presenter import serialize_game_analysis

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Reassess", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class AnalyzeRequest(BaseModel):
    pgn: str = Field(min_length=1, description="PGN text of the chess game")
    depth: int = Field(default=12, ge=1, le=24, description="Stockfish search depth")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/analyze")
def analyze_pgn(request: AnalyzeRequest) -> dict[str, Any]:
    try:
        game = import_game_from_pgn_text(request.pgn)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=f"Invalid PGN: {err}") from err

    record = to_record_game(game)
    if not record.plies:
        raise HTTPException(status_code=400, detail="No moves found in PGN.")

    try:
        analysis = analyze_game(record, depth=request.depth)
    except (FileNotFoundError, OSError, chess.engine.EngineError) as err:
        raise HTTPException(
            status_code=503,
            detail=f"Stockfish engine error: {err}",
        ) from err

    return serialize_game_analysis(analysis)


def main() -> None:
    host = os.getenv("WEB_HOST", "127.0.0.1")
    port = int(os.getenv("WEB_PORT", "8000"))
    uvicorn.run("web.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
