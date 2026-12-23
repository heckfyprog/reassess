from typing import Literal

import chess

from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceDetailValue,
    ImbalanceImpact,
    ImbalanceNote,
)

CENTRAL_FILES = (3, 4)
BishopType = Literal["good", "bad", "active"]
BishopColor = Literal["light", "dark"]
KnightType = Literal["passive", "active", "superior", "winning"]
CenterType = Literal["open", "semi_open", "closed"]

STRONG_BISHOPS: tuple[BishopType, ...] = ("good", "active")
STRONG_KNIGHTS: tuple[KnightType, ...] = ("active", "superior", "winning")


def _is_light(square: chess.Square) -> bool:
    return bool(chess.BB_SQUARES[square] & chess.BB_LIGHT_SQUARES)


def _bishop_color(square: chess.Square) -> BishopColor:
    return "light" if _is_light(square) else "dark"


def _center_openness(board: chess.Board) -> CenterType:
    locked_pairs = 0
    central_pawns = 0

    for sq in board.pieces(chess.PAWN, chess.WHITE):
        f = chess.square_file(sq)
        if f not in CENTRAL_FILES:
            continue
        central_pawns += 1
        r = chess.square_rank(sq)
        if r < 7 and board.piece_at(chess.square(f, r + 1)) == chess.Piece(chess.PAWN, chess.BLACK):
            locked_pairs += 1

    for sq in board.pieces(chess.PAWN, chess.BLACK):
        if chess.square_file(sq) in CENTRAL_FILES:
            central_pawns += 1

    if locked_pairs >= 2:
        return "closed"
    if locked_pairs == 0 and central_pawns <= 3:
        return "open"
    return "semi_open"


def _is_active_bishop(board: chess.Board, bishop: chess.Square, color: chess.Color) -> bool:
    opponent = not color

    attacks = board.attacks(bishop)
    targets = attacks & board.occupied_co[opponent]
    for sq in targets:
        if board.is_pinned(opponent, sq) and bishop in board.pin(opponent, sq):
            return True

    moves = attacks & ~board.occupied_co[color]
    opp_pawn_attacks = chess.SquareSet()
    for sq in board.pieces(chess.PAWN, opponent):
        opp_pawn_attacks |= board.attacks(sq)
    safe_moves = moves & ~opp_pawn_attacks
    if len(safe_moves) >= 6:
        return True

    rank = chess.square_rank(bishop)
    on_opp_half = rank >= 4 if color == chess.WHITE else rank <= 3
    return on_opp_half and len(safe_moves) >= 3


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
        b_type: BishopType
        if same_color_pawns < 4:
            b_type = "good"
        elif _is_active_bishop(board, bishop, color):
            b_type = "active"
        else:
            b_type = "bad"

        if b_color not in result or b_type == "bad":
            result[b_color] = b_type

    return result


def _is_knight_outpost(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    rel_rank = chess.square_rank(square) if color == chess.WHITE else 7 - chess.square_rank(square)
    if rel_rank not in (3, 4, 5, 6):
        return False

    own_pawn = chess.Piece(chess.PAWN, color)
    if not any(board.piece_at(att) == own_pawn for att in board.attackers(color, square)):
        return False

    file_idx = chess.square_file(square)
    adj_files = tuple(f for f in (file_idx - 1, file_idx + 1) if 0 <= f <= 7)
    raw_rank = chess.square_rank(square)
    for opp_pawn in board.pieces(chess.PAWN, not color):
        if chess.square_file(opp_pawn) not in adj_files:
            continue
        opp_rank = chess.square_rank(opp_pawn)
        if (color == chess.WHITE and opp_rank > raw_rank) or (
            color == chess.BLACK and opp_rank < raw_rank
        ):
            return False

    return True


def _classify_knights(board: chess.Board, color: chess.Color) -> dict[chess.Square, KnightType]:
    result: dict[chess.Square, KnightType] = {}
    for sq in board.pieces(chess.KNIGHT, color):
        rel_rank = chess.square_rank(sq) if color == chess.WHITE else 7 - chess.square_rank(sq)
        outpost = _is_knight_outpost(board, sq, color)
        if rel_rank <= 3:
            result[sq] = "superior" if outpost else "passive"
        elif rel_rank == 4:
            result[sq] = "superior" if outpost else "active"
        elif rel_rank == 5:
            result[sq] = "winning" if outpost else "superior"
        else:
            result[sq] = "winning"
    return result


def _describe_lost_minor(
    board: chess.Board,
    color: chess.Color,
    lost_bishops: list[BishopColor],
    lost_knights: list[chess.Square],
) -> tuple[str, str, bool] | None:
    if len(lost_bishops) == 1 and not lost_knights:
        b_col = lost_bishops[0]
        b_type = _classify_bishops(board, color)[b_col]
        return f"{b_col}_bishop", b_type, b_type in STRONG_BISHOPS

    if len(lost_knights) == 1 and not lost_bishops:
        k_sq = lost_knights[0]
        k_type = _classify_knights(board, color)[k_sq]
        return "knight", k_type, k_type in STRONG_KNIGHTS

    return None


def _note(
    code: str,
    impact: ImbalanceImpact,
    details: dict[str, ImbalanceDetailValue] | None = None,
) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.MINOR_PIECES,
        code=code,
        impact=impact,
        details=details,
    )


def analyze_minor_pieces(
    board_before: chess.Board,
    board_after: chess.Board,
) -> list[ImbalanceNote]:
    mover = board_before.turn
    opponent = not mover
    notes: list[ImbalanceNote] = []

    my_b_before = _classify_bishops(board_before, mover)
    my_b_after = _classify_bishops(board_after, mover)
    opp_b_before = _classify_bishops(board_before, opponent)
    opp_b_after = _classify_bishops(board_after, opponent)

    if len(my_b_before) < 2 and len(my_b_after) == 2:
        notes.append(_note("bishop_pair_gained", ImbalanceImpact.POSITIVE))
    elif len(my_b_before) == 2 and len(my_b_after) < 2 and len(opp_b_after) == 2:
        notes.append(_note("bishop_pair_lost", ImbalanceImpact.NEGATIVE))
    elif len(opp_b_before) == 2 and len(opp_b_after) < 2 and len(my_b_after) == 2:
        notes.append(_note("won_bishop_pair", ImbalanceImpact.POSITIVE))

    my_k_before = _classify_knights(board_before, mover)
    my_k_after = _classify_knights(board_after, mover)
    for sq, k_type in sorted(my_k_after.items()):
        if sq not in my_k_before and _is_knight_outpost(board_after, sq, mover):
            notes.append(
                _note(
                    "knight_outpost",
                    ImbalanceImpact.POSITIVE,
                    {"square": chess.square_name(sq), "knight_type": k_type},
                )
            )

    my_lost_b: list[BishopColor] = [c for c in my_b_before if c not in my_b_after]
    opp_lost_b: list[BishopColor] = [c for c in opp_b_before if c not in opp_b_after]
    my_lost_k = sorted(
        board_before.pieces(chess.KNIGHT, mover) - board_after.pieces(chess.KNIGHT, mover)
    )
    opp_lost_k = sorted(
        board_before.pieces(chess.KNIGHT, opponent) - board_after.pieces(chess.KNIGHT, opponent)
    )

    my_lost = _describe_lost_minor(board_before, mover, my_lost_b, my_lost_k)
    opp_lost = _describe_lost_minor(board_before, opponent, opp_lost_b, opp_lost_k)
    if my_lost is None or opp_lost is None:
        return notes

    my_piece, my_type, my_strong = my_lost
    opp_piece, opp_type, opp_strong = opp_lost
    center = _center_openness(board_after)
    details: dict[str, ImbalanceDetailValue] = {
        "my_piece": my_piece,
        "my_type": my_type,
        "opp_piece": opp_piece,
        "opp_type": opp_type,
        "center": center,
    }

    if not my_strong and opp_strong:
        notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif my_strong and not opp_strong:
        notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
    elif my_strong and opp_strong and center == "open":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif not my_strong and not opp_strong and center == "closed":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(_note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(_note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))

    return notes
