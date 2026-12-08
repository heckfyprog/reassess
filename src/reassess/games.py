# Import/Export games

import io
from collections.abc import Sequence
from pathlib import Path

import chess
import chess.pgn

from reassess.models import FullMove, GameHeaders, GameRecord, Ply


def import_game_from_pgn_text(pgn_text: str) -> chess.pgn.Game:
    """Load the first game from a PGN string."""
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError(f"There is no games in file {pgn_text}")
    return game


def import_game_from_pgn_file(path: Path) -> chess.pgn.Game:
    """Load the first game from a UTF-8 encoded PGN file."""
    return import_game_from_pgn_text(path.read_text(encoding="utf-8"))


def group_into_full_moves(plies: Sequence[Ply], start_number: int = 1) -> tuple[FullMove, ...]:
    """Group plies into full moves (white + black pair).

    Handles games started with Black's move and an unfinished last move.
    """
    full_moves: list[FullMove] = []
    number = start_number
    i = 0

    if plies and not plies[0].is_white:
        full_moves.append(FullMove(number, None, plies[0]))
        number += 1
        i = 1

    while i < len(plies):
        black = plies[i + 1] if i + 1 < len(plies) else None
        full_moves.append(FullMove(number, plies[i], black))
        number += 1
        i += 2

    return tuple(full_moves)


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
    start_number = board.fullmove_number
    plies: list[Ply] = []

    for node in game.mainline():
        move = node.move
        piece = board.piece_at(move.from_square)
        assert piece is not None
        fen_before = board.fen()
        san = board.san(move)
        board.push(move)
        fen_after = board.fen()
        plies.append(Ply(len(plies) + 1, piece.symbol(), san, move.uci(), fen_before, fen_after))

    moves = group_into_full_moves(plies, start_number)
    return GameRecord(headers=headers, plies=tuple(plies), moves=moves)


def parse_pgn(pgn_text: str) -> GameRecord:
    return to_record_game(import_game_from_pgn_text(pgn_text))
