import io
from dataclasses import dataclass
from pathlib import Path

import chess
import chess.pgn


@dataclass(frozen=True, slots=True)
class Ply:
    number: int
    piece: str
    san: str
    uci: str
    fen_before: str
    fen_after: str
    clock: float | None = None

    @property
    def is_white(self) -> bool:
        return self.piece.isupper()


@dataclass(frozen=True, slots=True)
class GameHeaders:
    white: str | None = None
    black: str | None = None
    white_elo: int | None = None
    black_elo: int | None = None
    result: str | None = None
    event: str | None = None
    date: str | None = None
    time_control: str | None = None
    eco: str | None = None


@dataclass(frozen=True, slots=True)
class GameRecord:
    headers: GameHeaders
    plies: tuple[Ply, ...]


def import_game_from_pgn_text(pgn_text: str) -> chess.pgn.Game:
    """Load the first game from a PGN string."""
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError("There is no games in file")
    if game.errors:
        raise ValueError("There are errors in file")
    return game


def import_game_from_pgn_file(path: Path) -> chess.pgn.Game:
    """Load the first game from a UTF-8 encoded PGN file."""
    return import_game_from_pgn_text(path.read_text(encoding="utf-8"))


def _clean_str(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    return None if cleaned in {"", "?", "-"} else cleaned


def _parse_elo(value: str | None) -> int | None:
    cleaned = _clean_str(value)
    if cleaned is None:
        return None
    try:
        elo = int(cleaned)
    except ValueError:
        return None
    return elo if elo > 0 else None


def parse_headers(raw: chess.pgn.Headers) -> GameHeaders:
    return GameHeaders(
        white=_clean_str(raw.get("White")),
        black=_clean_str(raw.get("Black")),
        white_elo=_parse_elo(raw.get("WhiteElo")),
        black_elo=_parse_elo(raw.get("BlackElo")),
        result=_clean_str(raw.get("Result")),
        event=_clean_str(raw.get("Event")),
        date=_clean_str(raw.get("Date")),
        time_control=_clean_str(raw.get("TimeControl")),
        eco=_clean_str(raw.get("ECO")),
    )


def to_record_game(game: chess.pgn.Game) -> GameRecord:
    """Convert a game tree into an immutable GameRecord.

    Args:
          game: Source game tree to convert.
    Returns:
          Normilized 'GameRecord' containing PGN headers and sequential plies.
    """
    headers = parse_headers(game.headers)
    board = game.board()
    plies: list[Ply] = []

    for node in game.mainline():
        move = node.move
        piece = board.piece_at(move.from_square)
        assert piece is not None
        fen_before = board.fen()
        san = board.san(move)
        board.push(move)
        fen_after = board.fen()
        plies.append(
            Ply(
                len(plies) + 1,
                piece.symbol(),
                san,
                move.uci(),
                fen_before,
                fen_after,
                clock=node.clock(),
            )
        )

    return GameRecord(headers=headers, plies=tuple(plies))


def parse_pgn(pgn_text: str) -> GameRecord:
    return to_record_game(import_game_from_pgn_text(pgn_text))
