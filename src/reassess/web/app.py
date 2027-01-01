from pathlib import Path
from typing import Any

import chess.engine
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from reassess.contracts import serialize_game_analysis
from reassess.engines.models import PositionEval, PvLine
from reassess.engines.stockfish import build_stockfish_layer
from reassess.games import GameHeaders, import_game_from_pgn_text, to_record_game
from reassess.pipeline import analyze_game
from reassess.web.config import is_dev_enabled

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEV_DIR = Path(__file__).resolve().parent / "dev"


class ParseRequest(BaseModel):
    pgn: str = Field(min_length=1, max_length=50_000)


class ParsedPly(BaseModel):
    ply_number: int
    is_white: bool
    san: str
    uci: str
    fen_after: str


class ParseResponse(BaseModel):
    headers: GameHeaders
    fens: list[str]
    plies: list[ParsedPly]


class ClientPvLine(BaseModel):
    eval_cp: int = Field(ge=-10_000, le=10_000)
    pv: list[str] = Field(default_factory=list, max_length=16)


class ClientPosEval(BaseModel):
    eval_cp: int = Field(ge=-10_000, le=10_000)
    best_pv: list[str] = Field(default_factory=list, max_length=16)
    refuting_moves: list[str] = Field(default_factory=list, max_length=8)
    lines: list[ClientPvLine] = Field(default_factory=list, max_length=8)


class AnalyzeRequest(BaseModel):
    pgn: str = Field(min_length=1, description="PGN text of the chess game")
    depth: int = Field(default=12, ge=1, le=24, description="Stockfish search depth")
    client_evals: list[ClientPosEval] | None = None


def create_app() -> FastAPI:
    application = FastAPI(title="Reassess", version="0.1.0")
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/api/parse")
    def parse(req: ParseRequest) -> ParseResponse:
        try:
            record = to_record_game(import_game_from_pgn_text(req.pgn))
        except ValueError as err:
            raise HTTPException(status_code=400, detail="Incorrect PGN") from err

        if not record.plies:
            raise HTTPException(status_code=400, detail="No moves found in PGN.")

        fens = [record.plies[0].fen_before, *(p.fen_after for p in record.plies)]
        plies = [
            ParsedPly(
                ply_number=p.number,
                is_white=p.is_white,
                san=p.san,
                uci=p.uci,
                fen_after=p.fen_after,
            )
            for p in record.plies
        ]
        return ParseResponse(headers=record.headers, fens=fens, plies=plies)

    @application.post("/api/analyze")
    def analyze_pgn(request: AnalyzeRequest) -> dict[str, Any]:
        try:
            game = import_game_from_pgn_text(request.pgn)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=f"Invalid PGN: {err}") from err

        record = to_record_game(game)
        if not record.plies:
            raise HTTPException(status_code=400, detail="No moves found in PGN.")

        sf_layer = None
        if request.client_evals is not None:
            pos_evals = [
                PositionEval(
                    eval_cp=item.eval_cp,
                    best_pv=tuple(item.best_pv),
                    refuting_moves=tuple(item.refuting_moves),
                    lines=tuple(
                        PvLine(eval_cp=line.eval_cp, pv=tuple(line.pv)) for line in item.lines
                    ),
                )
                for item in request.client_evals
            ]
            try:
                sf_layer = build_stockfish_layer(record, pos_evals)
            except ValueError as err:
                raise HTTPException(status_code=400, detail=str(err)) from err

        try:
            analysis = analyze_game(record, depth=request.depth, precomputed_sf=sf_layer)
        except (FileNotFoundError, OSError, chess.engine.EngineError) as err:
            raise HTTPException(
                status_code=503,
                detail=f"Stockfish engine error: {err}",
            ) from err

        return serialize_game_analysis(analysis)

    if is_dev_enabled() and DEV_DIR.is_dir():
        application.mount("/dev-assets", StaticFiles(directory=DEV_DIR), name="dev-assets")

        @application.get("/dev", include_in_schema=False)
        def dev_page() -> FileResponse:
            return FileResponse(DEV_DIR / "dev.html")

    return application


app = create_app()
