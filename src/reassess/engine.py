from reassess.imbalances import analyze_imbalances
from reassess.maia import analyze_maia
from reassess.models import GameAnalysis, GameRecord, MoveClass, PlyAnalysis
from reassess.stockfish import analyze_stockfish


def analyze_game(record: GameRecord) -> GameAnalysis:

    ply_analysis: list[PlyAnalysis] = []

    sf_layer = analyze_stockfish(record)
    maia_layer = analyze_maia(record)
    imb_layer = analyze_imbalances(record)

    for i, ply in enumerate(record.plies):
        sf = sf_layer[i] if i < len(sf_layer) else None
        maia = maia_layer[i] if i < len(maia_layer) else None
        imbs = imb_layer[i] if i < len(imb_layer) else None

        ply_analysis.append(
            PlyAnalysis(
                ply_number=ply.number,
                engine=sf,
                human=maia,
                imbalances=imbs,
                practical_loss=0.0,
                classification=MoveClass.GOOD,
                comment=None,
            )
        )

    white_accuracy = 0.0
    black_accuracy = 0.0

    game_analysis = GameAnalysis(
        mainline=record,
        ply_analyses=tuple(ply_analysis),
        white_accuracy=white_accuracy,
        black_accuracy=black_accuracy,
    )

    return game_analysis
