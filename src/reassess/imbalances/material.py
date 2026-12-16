import chess
from huggingface_hub import list_papers

from reassess.models import ImbalanceCategory, ImbalanceImpact, ImbalanceNote

PIECE_VALUE: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}

PIECE_NAME: dict[chess.PieceType, str] = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}

PROMOTION_PIECES: tuple[chess.PieceType, ...] = (
    chess.QUEEN,
    chess.ROOK,
    chess.BISHOP,
    chess.KNIGHT,
)


def _piece_counts(board: chess.Board, color:chess.Color) -> dict[chess.PieceType, int]:
    return {pt: len(board.pieces(pt, color)) for pt in PIECE_VALUE}


def count_material(board: chess.Board) -> int:
    white = _piece_counts(board, chess.WHITE)
    black = _piece_counts(board, chess.BLACK)
    return sum((white[pt] - black[pt]) * value for pt, value in PIECE_VALUE.items())


def _note(code: str, impact: ImbalanceImpact, description: str) -> ImbalanceNote:
    return ImbalanceNote(
        category=ImbalanceCategory.MATERIAL,
        code=code,
        impact=impact,
        description=description,
    )


def _single_net_piece(
        net_diff: dict[chess.PieceType, int],
        expected: int
) -> chess.PieceType | None:
    changed = [pt for pt, diff in net_diff.items() if diff != 0]
    if len(changed) == 1 and net_diff[changed[0]] == expected:
        return changed[0]
    return None


def analyze_material(board_before: chess.Board, board_after: chess.Board) -> list[ImbalanceNote]:
    mover = board_before.turn
    opponent = not mover

    mover_before = _piece_counts(board_before, mover)
    mover_after = _piece_counts(board_after, mover)
    opp_before = _piece_counts(board_before, opponent)
    opp_after = _piece_counts(board_after, opponent)

    mover_diff = {pt: mover_after[pt] - mover_before[pt] for pt in PIECE_VALUE}
    opp_diff = {pt: opp_after[pt] - opp_before[pt] for pt in PIECE_VALUE}
    net_diff = {pt: mover_diff[pt] - opp_diff[pt] for pt in PIECE_VALUE}
    net_delta = sum(net_diff[pt] * value for pt, value in PIECE_VALUE.items())

    if net_delta == 0:
        return []

    if (
        net_delta > 0
        and mover_diff[chess.PAWN] < 0
        and any(mover_diff[pt] > 0 for pt in PROMOTION_PIECES)
    ):
        return [_note("promotion", ImbalanceImpact.POSITIVE, f"Pawn promotion (+{net_delta}")]

    minor_net = net_diff[chess.BISHOP] + net_diff[chess.KNIGHT]
    if net_diff[chess.PAWN] == 0 and net_diff[chess.QUEEN] == 0:
        if net_delta == 0 and net_diff[chess.ROOK] == 1 and minor_net == -1:
            return [_note("exchange_won", ImbalanceImpact.POSITIVE, "Won the exchange")]
        if net_delta == -2 and net_diff[chess.ROOK] == -1 and minor_net == 1:
            return [_note("exchange_lost", ImbalanceImpact.NEGATIVE, "Lost the exchange")]

    won_piece = _single_net_piece(net_diff, expected=1)
    if won_piece is not None:
        return [
            _note(
                "material_gain",
                ImbalanceImpact.POSITIVE,
                f"Won a {PIECE_NAME[won_piece]} (+{net_delta})",
            )
        ]

    lost_piece = _single_net_piece(net_diff, expected=-1)
    if lost_piece is not None:
        return [
            _note(
                "material_lost",
                ImbalanceImpact.NEGATIVE,
                f"Lost a {PIECE_NAME[lost_piece]} ({net_delta})",
            )
        ]

    if net_delta > 0:
        return [_note("unequal_trade_won", ImbalanceImpact.POSITIVE, f"Favorable trade (+{net_delta})")]
    return [_note("unequal_tade_lost", ImbalanceImpact.NEGATIVE, f"Unfavorable trade ({net_delta})")]
