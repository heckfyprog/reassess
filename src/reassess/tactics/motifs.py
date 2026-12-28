import chess

from reassess.tactics.material import PIECE_VALUE
from reassess.tactics.models import TacticalCategory, TacticalImpact, TacticalNote


def _detect_mate_threat(board_after: chess.Board, mover: chess.Color) -> TacticalNote | None:
    if board_after.is_checkmate():
        return TacticalNote(TacticalCategory.MOTIF, "checkmate", TacticalImpact.POSITIVE)
    if board_after.is_game_over() or board_after.is_check():
        return None
    probe = board_after.copy(stack=False)
    probe.turn = mover
    for next_move in probe.legal_moves:
        probe.push(next_move)
        if probe.is_checkmate():
            return TacticalNote(TacticalCategory.THREAT, "checkmate", TacticalImpact.POSITIVE)
        probe.pop()
    return None


def _is_valuable_target(
    board: chess.Board,
    attacker_sq: chess.Square,
    target_sq: chess.Square,
    mover: chess.Color,
) -> bool:
    attacker = board.piece_at(attacker_sq)
    target = board.piece_at(target_sq)
    if attacker is None or target is None:
        return False
    if target.piece_type == chess.KING:
        return True
    opponent = not mover
    is_defended = board.is_attacked_by(opponent, target_sq)
    if not is_defended:
        return target.piece_type != chess.PAWN
    if attacker.piece_type == chess.KING:
        return False
    return PIECE_VALUE[attacker.piece_type] < PIECE_VALUE[target.piece_type]


def _detect_fork(
    board_after: chess.Board, move: chess.Move, mover: chess.Color
) -> TacticalNote | None:
    opponent = not mover
    attacked = board_after.attacks(move.to_square) & board_after.occupied_co[opponent]
    targets = [sq for sq in attacked if _is_valuable_target(board_after, move.to_square, sq, mover)]
    if len(targets) < 2:
        return None
    has_king = any(board_after.piece_type_at(sq) == chess.KING for sq in targets)
    code = "check_fork" if has_king else "fork"
    return TacticalNote(
        TacticalCategory.MOTIF, code, TacticalImpact.POSITIVE, {"targets": len(targets)}
    )


def _detect_discovered_check(board_after: chess.Board, move: chess.Move) -> TacticalNote | None:
    if not board_after.is_check():
        return None
    checkers = board_after.checkers()
    if len(checkers) >= 2:
        return TacticalNote(
            TacticalCategory.MOTIF,
            "double_check",
            TacticalImpact.POSITIVE,
        )
    if move.to_square not in checkers:
        return TacticalNote(
            TacticalCategory.MOTIF,
            "discovered_check",
            TacticalImpact.POSITIVE,
        )
    return None


def _detect_pin(
    board_after: chess.Board,
    move: chess.Move,
    mover: chess.Color,
) -> TacticalNote | None:
    piece = board_after.piece_at(move.to_square)
    if piece is None or piece.piece_type not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
        return None
    opponent = not mover
    for target_sq in board_after.attacks(move.to_square) & board_after.occupied_co[opponent]:
        if board_after.piece_type_at(target_sq) == chess.PAWN:
            continue
        if board_after.is_pinned(opponent, target_sq) and move.to_square in board_after.pin(
            opponent, target_sq
        ):
            return TacticalNote(TacticalCategory.MOTIF, "pin", TacticalImpact.POSITIVE)
    return None


def analyze_motifs(board_before: chess.Board, move: chess.Move) -> list[TacticalNote]:
    mover = board_before.turn
    board_after = board_before.copy(stack=False)
    board_after.push(move)

    checks = (
        _detect_mate_threat(board_after, mover),
        _detect_fork(board_after, move, mover),
        _detect_discovered_check(board_after, move),
        _detect_pin(board_after, move, mover),
    )
    return [note for note in checks if note is not None]
