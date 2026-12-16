from typing import Literal

import chess

from reassess.models import ImbalanceCategory, ImbalanceImpact, ImbalanceNote

CENTRAL_FILES = (2, 3, 4, 5)
BISHOP_TYPE = Literal["good", "bad", "active"]


def analyze_knights(board: chess.Board, color: chess.Color):
    pass


def _is_light(square: chess.Square) -> bool:
    return bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)


def _classify_bishops(board: chess.Board, color: chess.Color) -> dict[chess.Square, BISHOP_TYPE]:
    light_pawns = 0
    dark_pawns = 0

    for pawn in board.pieces(chess.PAWN, color):
        weight = 2 if chess.square_file(pawn) in CENTRAL_FILES else 1
        if _is_light(pawn):
            light_pawns += weight
        else:
            dark_pawns += weight

    result: dict[chess.Square, BISHOP_TYPE] = {}
    for bishop in board.pieces(chess.BISHOP, color):
        same_color_pawns = light_pawns if _is_light(bishop) else dark_pawns
        result[bishop] = "bad" if same_color_pawns >= 4 else "good"

    return result


def analyze_bishops(board: chess.Board, color: chess.Color) -> list[ImbalanceNote]:
    result: list[ImbalanceNote] = []

    for sq, bishop_type in _classify_bishops(board, color).items():
        sq_color = "light" if _is_light(sq) else "dark"
        sq_name = chess.square_name(sq)
        result.append(
            _note(
                "bishop_type",
                ImbalanceImpact.NEUTRAL,
                f"{sq_color} bishop on {sq_name}: {bishop_type}",
            )
        )

    return result


def _note(code: str, impact: ImbalanceImpact, description: str) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.MINOR_PIECES,
        code=code,
        impact=impact,
        description=description,
    )


def analyze_minor_pieces(
    board_before: chess.Board, board_after: chess.Board
) -> list[ImbalanceNote]:
    mover = board_before.turn

    bishops_analysis = analyze_bishops(board_after, mover)
    knights_analysis = analyze_knights(board_after, mover)

    notes: list[ImbalanceNote] = []

    notes.extend(bishops_analysis)

    return notes
