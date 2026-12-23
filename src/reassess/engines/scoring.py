from reassess.engines.models import DEFAULT_ELO, MoveClass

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
