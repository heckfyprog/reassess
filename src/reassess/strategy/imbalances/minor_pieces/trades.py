import chess

from reassess.strategy.context import BoardContext
from reassess.strategy.imbalances.minor_pieces._common import note
from reassess.strategy.imbalances.minor_pieces.bishops import (
    STRONG_BISHOPS,
    BishopColor,
    classify_bishops,
)
from reassess.strategy.imbalances.minor_pieces.knights import (
    STRONG_KNIGHTS,
    classify_knights,
    is_knight_outpost,
)
from reassess.strategy.models import ImbalanceDetailValue, ImbalanceImpact, ImbalanceNote


def _describe_lost_minor(
    ctx: BoardContext,
    color: chess.Color,
    lost_bishops: list[BishopColor],
    lost_knights: list[chess.Square],
) -> tuple[str, str, bool] | None:
    if len(lost_bishops) == 1 and not lost_knights:
        b_col = lost_bishops[0]
        b_type = classify_bishops(ctx, color)[b_col]
        return f"{b_col}_bishop", b_type, b_type in STRONG_BISHOPS

    if len(lost_knights) == 1 and not lost_bishops:
        k_sq = lost_knights[0]
        k_type = classify_knights(ctx, color)[k_sq]
        return "knight", k_type, k_type in STRONG_KNIGHTS

    return None


def analyze_minor_trades(ctx_before: BoardContext, ctx_after: BoardContext) -> list[ImbalanceNote]:
    board_before = ctx_before.board
    board_after = ctx_after.board
    mover = board_before.turn
    opponent = not mover

    notes: list[ImbalanceNote] = []

    my_b_before = classify_bishops(ctx_before, mover)
    my_b_after = classify_bishops(ctx_after, mover)
    opp_b_before = classify_bishops(ctx_before, opponent)
    opp_b_after = classify_bishops(ctx_after, opponent)

    if len(my_b_before) < 2 and len(my_b_after) == 2:
        notes.append(note("bishop_pair_gained", ImbalanceImpact.POSITIVE))
    elif len(my_b_before) == 2 and len(my_b_after) < 2 and len(opp_b_after) == 2:
        notes.append(note("bishop_pair_lost", ImbalanceImpact.NEGATIVE))
    elif len(opp_b_before) == 2 and len(opp_b_after) < 2 and len(my_b_after) == 2:
        notes.append(note("won_bishop_pair", ImbalanceImpact.POSITIVE))

    my_k_before = classify_knights(ctx_before, mover)
    my_k_after = classify_knights(ctx_after, mover)
    for sq, k_type in sorted(my_k_after.items()):
        if sq not in my_k_before and is_knight_outpost(ctx_after, sq, mover):
            notes.append(
                note(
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

    my_lost = _describe_lost_minor(ctx_before, mover, my_lost_b, my_lost_k)
    opp_lost = _describe_lost_minor(ctx_before, opponent, opp_lost_b, opp_lost_k)
    if my_lost is None or opp_lost is None:
        return notes

    my_piece, my_type, my_strong = my_lost
    opp_piece, opp_type, opp_strong = opp_lost
    center = ctx_after.center
    details: dict[str, ImbalanceDetailValue] = {
        "my_piece": my_piece,
        "my_type": my_type,
        "opp_piece": opp_piece,
        "opp_type": opp_type,
        "center": center,
    }

    if not my_strong and opp_strong:
        notes.append(note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif my_strong and not opp_strong:
        notes.append(note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
    elif my_strong and opp_strong and center == "open":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
    elif not my_strong and not opp_strong and center == "closed":
        if "bishop" in my_piece and opp_piece == "knight":
            notes.append(note("favorable_minor_trade", ImbalanceImpact.POSITIVE, details))
        elif my_piece == "knight" and "bishop" in opp_piece:
            notes.append(note("unfavorable_minor_trade", ImbalanceImpact.NEGATIVE, details))
    return notes
