from dataclasses import dataclass

import chess

from reassess.commentary.badges import MoveBadge, detect_badges
from reassess.engines.book import STARTING_KEY, is_book_position, position_key
from reassess.engines.maia import analyze_maia
from reassess.engines.models import MaiaLayer, MoveClass, StockfishLayer
from reassess.engines.scoring import BADMOVE_CLASSES, calc_practical_loss, classify_move
from reassess.engines.stockfish import analyze_stockfish
from reassess.games import GameRecord
from reassess.strategy.analyzer import analyze_strategy
from reassess.strategy.models import StrategyLayer
from reassess.tactics.analyzer import analyze_tactics
from reassess.tactics.models import TacticalLayer


@dataclass(frozen=True, slots=True)
class PlyAnalysis:
    ply_number: int
    engine: StockfishLayer | None
    human: MaiaLayer | None
    tactics: TacticalLayer | None
    strategy: StrategyLayer | None
    practical_loss: float
    classification: MoveClass
    badges: tuple[MoveBadge, ...] = ()
    comment: str | None = None


@dataclass(frozen=True, slots=True)
class GameAnalysis:
    mainline: GameRecord
    ply_analyses: tuple[PlyAnalysis, ...]
    white_accuracy: float
    black_accuracy: float

    @property
    def comments(self) -> tuple[PlyAnalysis, ...]:
        return tuple(p for p in self.ply_analyses if p.comment is not None)


def analyze_game(
    record: GameRecord,
    depth: int = 12,
    precomputed_sf: tuple[StockfishLayer, ...] | None = None,
) -> GameAnalysis:
    sf_layer = analyze_stockfish(record, depth=depth) if precomputed_sf is None else precomputed_sf
    refuting_by_ply = {sf.ply_number: sf.refuting_moves for sf in sf_layer if sf.refuting_moves}
    played_prob_plies = {sf.ply_number for sf in sf_layer if sf.is_sharp and sf.win_loss <= 1.5}

    try:
        maia_layer = analyze_maia(
            record,
            refuting_by_ply=refuting_by_ply,
            played_prob_plies=played_prob_plies,
        )
    except ImportError:
        maia_layer = ()

    practical_losses: list[float] = []
    classifications: list[MoveClass] = []
    bad_plies: set[int] = set()

    in_book = bool(record.plies) and position_key(record.plies[0].fen_before) == STARTING_KEY

    for i, ply in enumerate(record.plies):
        sf = sf_layer[i] if i < len(sf_layer) else None
        maia = maia_layer[i] if i < len(maia_layer) else None
        opp_elo = record.headers.black_elo if ply.is_white else record.headers.white_elo

        is_forced = chess.Board(ply.fen_before).legal_moves.count() == 1
        book_hit = in_book and is_book_position(ply.fen_after)

        if is_forced:
            practical_loss = 0.0
            classification = MoveClass.FORCED
            in_book = book_hit
        elif sf is not None:
            raw_loss = calc_practical_loss(
                sf.win_loss,
                maia.refutation_prob if maia is not None else None,
                opp_elo,
            )
            classification = classify_move(raw_loss, is_book=book_hit)
            if classification == MoveClass.BOOK:
                practical_loss = 0.0
            else:
                practical_loss = raw_loss
                in_book = False
        else:
            practical_loss = 0.0
            classification = MoveClass.BOOK if book_hit else MoveClass.GOOD
            in_book = book_hit

        practical_losses.append(practical_loss)
        classifications.append(classification)
        if classification in BADMOVE_CLASSES:
            bad_plies.add(ply.number)

    tactics_layer = analyze_tactics(
        record,
        best_pv=tuple(sf.best_pv for sf in sf_layer),
        bad_plies=bad_plies,
    )
    strategy_layer = analyze_strategy(record)

    ply_analysis: list[PlyAnalysis] = []
    for i, ply in enumerate(record.plies):
        sf = sf_layer[i] if i < len(sf_layer) else None
        maia = maia_layer[i] if i < len(maia_layer) else None
        tactics = (
            tactics_layer[i] if i < len(tactics_layer) else TacticalLayer(ply_number=ply.number)
        )
        strategy = (
            strategy_layer[i] if i < len(strategy_layer) else StrategyLayer(ply_number=ply.number)
        )

        badges = detect_badges(
            ply=ply,
            classification=classifications[i],
            practical_loss=practical_losses[i],
            sf=sf,
            maia=maia,
            tactics=tactics,
            strategy=strategy,
            prev_ply=record.plies[i - 1] if i > 0 else None,
            prev_classification=classifications[i - 1] if i > 0 else None,
            prev_sf=sf_layer[i - 1] if i > 0 and i - 1 < len(sf_layer) else None,
            prev_tactics=ply_analysis[-1].tactics if ply_analysis else None,
        )

        ply_analysis.append(
            PlyAnalysis(
                ply_number=ply.number,
                engine=sf,
                human=maia,
                tactics=tactics,
                strategy=strategy,
                practical_loss=practical_losses[i],
                classification=classifications[i],
                badges=badges,
                comment=None,
            )
        )

    return GameAnalysis(
        mainline=record,
        ply_analyses=tuple(ply_analysis),
        white_accuracy=0.0,
        black_accuracy=0.0,
    )
