import chess

from reassess.models import ImbalanceCategory, ImbalanceImpact, ImbalanceNote

PIECE_VALUE: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def count_material(board: chess.Board) -> int:
    white_total = 0
    black_total = 0
    for piece_type, value in PIECE_VALUE.items():
        white_total += value * len(board.pieces(piece_type, chess.WHITE))
        black_total += value * len(board.pieces(piece_type, chess.BLACK))
    return white_total - black_total


def analyze_material(board_before: chess.Board, board_after: chess.Board) -> ImbalanceNote | None:
    category = ImbalanceCategory.MATERIAL

    delta = count_material(board_after) - count_material(board_before)
    if board_before.turn == chess.BLACK:
        delta = -delta
    if delta == 0:
        return None

    if delta > 0:
        code = "material_gain"
        impact = ImbalanceImpact.POSITIVE
        description = f"Win material (+{delta})"
    else:
        code = "material_loss"
        impact = ImbalanceImpact.NEGATIVE
        description = f"Lose material ({delta})"

    return ImbalanceNote(
        category=category,
        code=code,
        impact=impact,
        description=description,
    )
