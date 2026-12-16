from dataclasses import dataclass
from typing import Literal

import chess

from reassess.models import ImbalanceCategory, ImbalanceImpact, ImbalanceNote

CENTRAL_FILES = (2, 3, 4, 5)
QUEENSIDE_FILES = (0, 1, 2)
KINGSIDE_FILES = (5, 6, 7)
BishopType = Literal["good", "bad", "active"]
BishopColor = Literal["light", "dark"]
CenterType = Literal["open", "semi_open", "closed"]


@dataclass(frozen=True, slots=True)
class _SideMinorState:
    bishops: dict[BishopColor, BishopType]
    bishop_count: int
    knight_count: int
    outposts: frozenset[chess.Square]


def _center_openness(board: chess.Board) -> CenterType:
    locked_pairs = 0
    central_pawns = 0

    for sq in board.pieces(chess.PAWN, chess.WHITE):
        f = chess.square_file(sq)
        if f not in CENTRAL_FILES:
            continue
        central_pawns += 1
        r = chess.square_rank(sq)
        if r < 7:
            front = chess.square(f, r + 1)
            if board.piece_at(front) == chess.Piece(chess.PAWN, chess.BLACK):
                locked_pairs += 1

    for sq in board.pieces(chess.PAWN, chess.BLACK):
        if chess.square_file(sq) in CENTRAL_FILES:
            central_pawns += 1

    if locked_pairs >= 2:
        return "closed"
    if locked_pairs == 0 and central_pawns < 3:
        return "open"
    return "semi_open"


def _is_light(square: chess.Square) -> bool:
    return bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)


def _is_knight_outpost(
    board: chess.Board,
    square: chess.Square,
    color: chess.Color,
) -> bool:
    rank = chess.square_rank(square)
    if color == chess.WHITE and rank not in (4, 5, 6):
        return False
    if color == chess.BLACK and rank not in (1, 2, 3):
        return False

    own_pawn = chess.Piece(chess.PAWN, color)
    defended_by_pawn = any(
        board.piece_at(att) == own_pawn for att in board.attackers(color, square)
    )
    if not defended_by_pawn:
        return False

    file_idx = chess.square_file(square)
    adj_files = tuple(f for f in (file_idx - 1, file_idx + 1) if 0 <= f <= 7)
    for opp_pawn in board.pieces(chess.PAWN, not color):
        if chess.square_file(opp_pawn) not in adj_files:
            continue
        opp_rank = chess.square_rank(opp_pawn)
        if color == chess.WHITE and opp_rank > rank:
            return False
        if color == chess.BLACK and opp_rank < rank:
            return False

    return True


def analyze_knights(board: chess.Board, color: chess.Color):
    return frozenset(
        sq for sq in board.pieces(chess.KNIGHT, color) if _is_knight_outpost(board, sq, color)
    )


def _bishop_color(square: chess.Square) -> BishopColor:
    return "light" if _is_light(square) else "dark"


def _classify_bishops(board: chess.Board, color: chess.Color) -> dict[BishopColor, BishopType]:
    light_pawns = 0
    dark_pawns = 0

    for pawn in board.pieces(chess.PAWN, color):
        weight = 2 if chess.square_file(pawn) in CENTRAL_FILES else 1
        if _is_light(pawn):
            light_pawns += weight
        else:
            dark_pawns += weight

    result: dict[BishopColor, BishopType] = {}
    for bishop in board.pieces(chess.BISHOP, color):
        b_color = _bishop_color(bishop)
        same_color_pawns = light_pawns if b_color == "light" else dark_pawns
        b_type: BishopType = "bad" if same_color_pawns > 4 else "good"
        if b_color not in result or b_type == "bad":
            result[b_color] = b_type

    return result


def _mutual_bishop_pair(
    board: chess.Board, mover: chess.Color
) -> set[tuple[chess.Square, chess.Square]]:
    pairs: set[tuple[chess.Square, chess.Square]] = set()
    opp_bishops = board.pieces(chess.BISHOP, not mover)
    for my_sq in board.pieces(chess.BISHOP, mover):
        attacks = board.attacks(my_sq)
        for opp_sq in opp_bishops:
            if opp_sq in attacks and my_sq in board.attacks(opp_sq):
                pairs.add((my_sq, opp_sq))
    return pairs


def analyze_bishops(board: chess.Board, color: chess.Color) -> list[ImbalanceNote]:
    result: list[ImbalanceNote] = []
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

    notes: list[ImbalanceNote] = []

    notes.extend(bishops_analysis)

    return notes
