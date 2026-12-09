from reassess.imbalances import analyze_imbalances
from reassess.maia import analyze_maia
from reassess.models import GameAnalysis, GameRecord, MoveClass, PlyAnalysis
from reassess.stockfish import analyze_stockfish


def analyze_game(record: GameRecord) -> GameAnalysis:

    ply_analysis: list[PlyAnalysis] = []

    sf_layer = analyze_stockfish(record)
    maia_layer = analyze_maia(record)
    imb_layer = analyze_imbalances(record)

    for ply, sf, maia, imbs in zip(record.plies, sf_layer, maia_layer, imb_layer, strict=False):
        _practical_loss = 0.0
        _move_classification = MoveClass.GOOD
        _commentary = "good"

        ply_analysis.append(
            PlyAnalysis(
                ply_number=ply.number,
                engine=sf,
                human=maia,
                imbalances=imbs,
                practical_loss=_practical_loss,
                classification=_move_classification,
                comment=_commentary,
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
