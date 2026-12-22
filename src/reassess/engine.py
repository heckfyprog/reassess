import chess

from reassess.imbalances import analyze_imbalances
from reassess.imbalances.pipeline import detect_window_imbalances
from reassess.maia import analyze_maia
from reassess.models import (
    DEFAULT_ELO,
    GameAnalysis,
    GameRecord,
    ImbalanceImpact,
    ImbalanceLayer,
    ImbalanceNote,
    MoveClass,
    Ply,
    PlyAnalysis,
)
from reassess.stockfish import analyze_stockfish

BADMOVE_CLASSES: tuple[MoveClass, ...] = (
    MoveClass.INACCURACY,
    MoveClass.MISTAKE,
    MoveClass.BLUNDER,
)

MAIA_5M_CURVE: tuple[tuple[int, float], ...] = (
    (600, 0.463),
    (800, 0.484),
    (1000, 0.518),
    (1200, 0.535),
    (1400, 0.547),
    (1600, 0.556),
    (1800, 0.563),
    (2000, 0.572),
    (2200, 0.582),
    (2300, 0.589),
    (2400, 0.586),
    (2600, 0.581),
    (2800, 0.553),
    (2900, 0.513),
)


def maia_weight(elo: int | None) -> float:
    rating = elo if elo is not None else DEFAULT_ELO

    if rating <= MAIA_5M_CURVE[0][0]:
        return MAIA_5M_CURVE[0][1]
    if rating >= MAIA_5M_CURVE[-1][0]:
        return MAIA_5M_CURVE[-1][1]

    for (r1, w1), (r2, w2) in zip(MAIA_5M_CURVE, MAIA_5M_CURVE[1:], strict=False):
        if r1 <= rating <= r2:
            t = (rating - r1) / (r2 - r1)
            return round(w1 + t * (w2 - w1), 4)

    return MAIA_5M_CURVE[0][1]


def calc_practical_loss(
    win_loss: float,
    refutation_prob: float | None,
    opponent_elo: int | None,
) -> float:
    if win_loss <= 0.0:
        return 0.0
    if refutation_prob is None:
        return round(win_loss, 2)

    w_maia = maia_weight(opponent_elo)
    p = max(0.0, min(1.0, refutation_prob))
    multiplier = (1.0 - w_maia) + w_maia * p
    return round(win_loss * multiplier, 2)


def classify_move(practical_loss: float, is_forced: bool = False) -> MoveClass:
    if is_forced:
        return MoveClass.FORCED
    if practical_loss >= 20.0:
        return MoveClass.BLUNDER
    if practical_loss >= 10.0:
        return MoveClass.MISTAKE
    if practical_loss >= 5.0:
        return MoveClass.INACCURACY
    if practical_loss >= 0.5:
        return MoveClass.GOOD
    return MoveClass.GREAT


def _flip_impact(impact: ImbalanceImpact) -> ImbalanceImpact:
    if impact == ImbalanceImpact.POSITIVE:
        return ImbalanceImpact.NEGATIVE
    if impact == ImbalanceImpact.NEGATIVE:
        return ImbalanceImpact.POSITIVE
    return ImbalanceImpact.NEUTRAL


def _detect_refutation_notes(
    ply: Ply,
    best_pv: tuple[str, ...],
) -> tuple[ImbalanceNote, ...]:
    if not best_pv:
        return ()

    board_before_ply = chess.Board(ply.fen_before)
    played_move = chess.Move.from_uci(ply.uci)
    was_capture = board_before_ply.is_capture(played_move)

    board_after_ply = chess.Board(ply.fen_after)
    first_reply = chess.Move.from_uci(best_pv[0])
    if first_reply not in board_after_ply.legal_moves:
        return ()

    is_recapture = was_capture and first_reply.to_square == played_move.to_square
    board_start = board_before_ply if is_recapture else board_after_ply
    board_end = board_after_ply.copy()

    for idx, uci in enumerate(best_pv):
        move = chess.Move.from_uci(uci)
        if move not in board_end.legal_moves:
            break
        is_tactical = board_end.is_capture(move) or move.promotion is not None
        if idx > 0 and not is_tactical:
            break
        board_end.push(move)

    raw_notes = detect_window_imbalances(board_start, board_end)
    return tuple(
        ImbalanceNote(
            category=note.category,
            code=f"allows_{note.code}",
            impact=_flip_impact(note.impact),
            details=note.details,
        )
        for note in raw_notes
    )


def analyze_game(record: GameRecord, depth: int = 12) -> GameAnalysis:
    ply_analysis: list[PlyAnalysis] = []

    sf_layer = analyze_stockfish(record, depth=depth)
    refuting_by_ply = {sf.ply_number: sf.refuting_moves for sf in sf_layer if sf.refuting_moves}

    try:
        maia_layer = analyze_maia(record, refuting_by_ply=refuting_by_ply)
    except ImportError:
        maia_layer = ()

    imb_layer = analyze_imbalances(record, best_pv=tuple(sf.best_pv for sf in sf_layer))

    for i, ply in enumerate(record.plies):
        sf = sf_layer[i] if i < len(sf_layer) else None
        maia = maia_layer[i] if i < len(maia_layer) else None
        base_imbs = imb_layer[i] if i < len(imb_layer) else ImbalanceLayer(ply_number=ply.number)

        opp_elo = record.headers.black_elo if ply.is_white else record.headers.white_elo
        if sf is not None:
            practical_loss = calc_practical_loss(
                sf.win_loss,
                maia.refutation_prob if maia is not None else None,
                opp_elo,
            )
            classification = classify_move(practical_loss)
        else:
            practical_loss = 0.0
            classification = MoveClass.GOOD

        ref_notes = (
            _detect_refutation_notes(ply, sf.best_pv)
            if sf is not None and classification in BADMOVE_CLASSES
            else ()
        )
        imbs = ImbalanceLayer(
            ply_number=ply.number,
            notes=base_imbs.notes,
            refutation_notes=ref_notes,
        )

        ply_analysis.append(
            PlyAnalysis(
                ply_number=ply.number,
                engine=sf,
                human=maia,
                imbalances=imbs,
                practical_loss=practical_loss,
                classification=classification,
                comment=None,
            )
        )

    return GameAnalysis(
        mainline=record,
        ply_analyses=tuple(ply_analysis),
        white_accuracy=0.0,
        black_accuracy=0.0,
    )
