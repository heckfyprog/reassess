from dataclasses import dataclass
from typing import Literal

import chess

CORE_CENTER_FILES: tuple[int, ...] = (3, 4)
EXTENDED_CENTER_FILES: tuple[int, ...] = (2, 3, 4, 5)

SquareColor = Literal["light", "dark"]
CenterType = Literal["open", "semi_open", "closed"]
GamePhase = Literal["opening", "middlegame", "endgame"]
BoardWing = Literal["queenside", "center", "kingside"]

_WHITE_HOME_MINORS: tuple[chess.Square, ...] = (chess.B1, chess.C1, chess.F1, chess.G1)
_BLACK_HOME_MINORS: tuple[chess.Square, ...] = (chess.B8, chess.C8, chess.F8, chess.G8)

_NON_PAWN_WEIGHTS: tuple[tuple[chess.PieceType, int], ...] = (
    (chess.KNIGHT, 3),
    (chess.BISHOP, 3),
    (chess.ROOK, 5),
    (chess.QUEEN, 9),
)


def is_light_square(square: chess.Square) -> bool:
    return bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)


def square_color(square: chess.Square) -> SquareColor:
    return "light" if is_light_square(square) else "dark"


def relative_rank(square: chess.Square, color: chess.Color) -> int:
    rank = chess.square_rank(square)
    return rank if color == chess.WHITE else 7 - rank


def file_wing(file_idx: int) -> BoardWing:
    if file_idx <= 2:
        return "queenside"
    if file_idx >= 5:
        return "kingside"
    return "center"


@dataclass(frozen=True, slots=True)
class SideContext:
    color: chess.Color
    pawns_by_file: tuple[tuple[chess.Square, ...], ...]
    half_open_files: frozenset[int]
    pawn_attacks: chess.SquareSet
    pawn_future_attacks: chess.SquareSet
    all_attacks: chess.SquareSet
    attack_counts: tuple[int, ...]
    king_square: chess.Square | None
    king_wing: BoardWing
    king_zone: chess.SquareSet
    non_pawn_material: int

    def pawns_on_file(self, file_idx: int) -> tuple[chess.Square, ...]:
        if not 0 <= file_idx <= 7:
            return ()
        return self.pawns_by_file[file_idx]

    def pawn_count_on_file(self, file_idx: int) -> int:
        if not 0 <= file_idx <= 7:
            return 0
        return len(self.pawns_by_file[file_idx])

    def can_pawn_control(self, square: chess.Square) -> bool:
        return square in self.pawn_future_attacks

    def attack_count(self, square: chess.Square) -> int:
        return self.attack_counts[square]


@dataclass(frozen=True, slots=True)
class BoardContext:
    board: chess.Board
    center: CenterType
    phase: GamePhase
    open_files: frozenset[int]
    white: SideContext
    black: SideContext

    def side(self, color: chess.Color) -> SideContext:
        return self.white if color == chess.WHITE else self.black

    def opponent(self, color: chess.Color) -> SideContext:
        return self.black if color == chess.WHITE else self.white

    def control_balance(self, square: chess.Square, color: chess.Color) -> int:
        return self.side(color).attack_counts[square] - self.opponent(color).attack_counts[square]

    def is_safe_for_piece(self, square: chess.Square, color: chess.Color) -> bool:
        opp = self.opponent(color)
        if square in opp.pawn_attacks:
            return False
        return opp.attack_counts[square] == 0 or self.control_balance(square, color) >= 0

    def is_outpost_square(self, square: chess.Square, color: chess.Color) -> bool:
        if relative_rank(square, color) not in (3, 4, 5, 6):
            return False
        if self.opponent(color).can_pawn_control(square):
            return False
        if square in self.side(color).pawn_attacks:
            return True
        file_idx = chess.square_file(square)
        return (
            file_idx not in (0, 7)
            and self.side(color).attack_counts[square] > 0
            and self.is_safe_for_piece(square, color)
        )


def _center_openness(board: chess.Board) -> CenterType:
    locked_pairs = 0
    central_pawns = 0

    for sq in board.pieces(chess.PAWN, chess.WHITE):
        f = chess.square_file(sq)
        if f not in CORE_CENTER_FILES:
            continue
        central_pawns += 1
        r = chess.square_rank(sq)
        if r < 7 and board.piece_at(chess.square(f, r + 1)) == chess.Piece(chess.PAWN, chess.BLACK):
            locked_pairs += 1

    for sq in board.pieces(chess.PAWN, chess.BLACK):
        if chess.square_file(sq) in CORE_CENTER_FILES:
            central_pawns += 1

    if locked_pairs >= 2:
        return "closed"
    if locked_pairs == 0 and central_pawns <= 3:
        return "open"
    return "semi_open"


def _undeveloped_minors(board: chess.Board, color: chess.Color) -> int:
    squares = _WHITE_HOME_MINORS if color == chess.WHITE else _BLACK_HOME_MINORS
    expected = (chess.KNIGHT, chess.BISHOP, chess.BISHOP, chess.KNIGHT)
    count = 0
    for sq, piece_type in zip(squares, expected, strict=True):
        piece = board.piece_at(sq)
        if piece is not None and piece.color == color and piece.piece_type == piece_type:
            count += 1
    return count


def _non_pawn_material(board: chess.Board, color: chess.Color) -> int:
    return sum(len(board.pieces(pt, color)) * weight for pt, weight in _NON_PAWN_WEIGHTS)


def _game_phase(board: chess.Board, white_npm: int, black_npm: int) -> GamePhase:
    total_npm = white_npm + black_npm

    if total_npm <= 20 or (white_npm <= 13 and black_npm <= 13):
        return "endgame"

    undeveloped = _undeveloped_minors(board, chess.WHITE) + _undeveloped_minors(board, chess.BLACK)
    if board.fullmove_number <= 8 or (board.fullmove_number <= 12 and undeveloped >= 3):
        return "opening"

    return "middlegame"


def _pawns_by_file(board: chess.Board, color: chess.Color) -> tuple[tuple[chess.Square, ...], ...]:
    buckets: list[list[chess.Square]] = [[] for _ in range(8)]
    for sq in board.pieces(chess.PAWN, color):
        buckets[chess.square_file(sq)].append(sq)
    reverse = color == chess.BLACK
    return tuple(
        tuple(sorted(squares, key=chess.square_rank, reverse=reverse)) for squares in buckets
    )


def _attack_maps(
    board: chess.Board,
    color: chess.Color,
) -> tuple[chess.SquareSet, chess.SquareSet, tuple[int, ...]]:
    count = [0] * 64
    all_attacks = chess.SquareSet()
    pawn_attacks = chess.SquareSet()

    for sq in chess.SquareSet(board.occupied_co[color]):
        attacks = board.attacks(sq)
        all_attacks |= attacks
        if board.piece_type_at(sq) == chess.PAWN:
            pawn_attacks |= attacks
        for target in attacks:
            count[target] += 1

    return pawn_attacks, all_attacks, tuple(count)


def _pawn_future_attacks(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    span = chess.SquareSet()
    for sq in board.pieces(chess.PAWN, color):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        ranks = range(r + 1, 8) if color == chess.WHITE else range(r - 1, -1, -1)
        for adj_f in (f - 1, f + 1):
            if 0 <= adj_f <= 7:
                for target_r in ranks:
                    span.add(chess.square(adj_f, target_r))
    return span


def _king_zone(king_sq: chess.Square | None, color: chess.Color) -> chess.SquareSet:
    if king_sq is None:
        return chess.SquareSet()
    kf = chess.square_file(king_sq)
    kr = chess.square_rank(king_sq)
    forward = 1 if color == chess.WHITE else -1
    zone = chess.SquareSet()
    for df in (-1, 0, 1):
        f = kf + df
        if not 0 <= f <= 7:
            continue
        for dr in (-1, 0, 1, 2 * forward):
            r = kr + dr
            if 0 <= r <= 7:
                zone.add(chess.square(f, r))
    return zone


def _build_side(
    board: chess.Board,
    color: chess.Color,
    own_pawns: tuple[tuple[chess.Square, ...], ...],
    opp_pawns: tuple[tuple[chess.Square, ...], ...],
    npm: int,
) -> SideContext:
    half_open = frozenset(f for f in range(8) if not own_pawns[f] and bool(opp_pawns[f]))
    pawn_attacks, all_attacks, attack_count = _attack_maps(board, color)
    king_sq = board.king(color)
    king_wing: BoardWing = (
        file_wing(chess.square_file(king_sq)) if king_sq is not None else "center"
    )
    return SideContext(
        color=color,
        pawns_by_file=own_pawns,
        half_open_files=half_open,
        pawn_attacks=pawn_attacks,
        pawn_future_attacks=_pawn_future_attacks(board, color),
        all_attacks=all_attacks,
        attack_counts=attack_count,
        king_square=king_sq,
        king_wing=king_wing,
        king_zone=_king_zone(king_sq, color),
        non_pawn_material=npm,
    )


def build_context(board: chess.Board) -> BoardContext:
    white_pawns = _pawns_by_file(board, chess.WHITE)
    black_pawns = _pawns_by_file(board, chess.BLACK)
    white_npm = _non_pawn_material(board, chess.WHITE)
    black_npm = _non_pawn_material(board, chess.BLACK)

    open_files = frozenset(f for f in range(8) if not white_pawns[f] and not black_pawns[f])

    return BoardContext(
        board=board,
        center=_center_openness(board),
        phase=_game_phase(board, white_npm, black_npm),
        open_files=open_files,
        white=_build_side(board, chess.WHITE, white_pawns, black_pawns, white_npm),
        black=_build_side(board, chess.BLACK, black_pawns, white_pawns, black_npm),
    )
