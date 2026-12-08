from reassess.models import GameAnalysis, GameRecord, MoveClass, PlyAnalysis


def evaluate_accuracy(plies: tuple[PlyAnalysis, ...]) -> float:
    result = 0.0
    return result


def analyze_game(record: GameRecord) -> GameAnalysis:

    ply_analysis: list[PlyAnalysis] = []

    for _ply in record.plies:
        ply_analysis.append(PlyAnalysis(_ply.number, "0", "0", 0, 0, 0.0, 0.0, MoveClass.GOOD))

    white_accuracy = evaluate_accuracy(tuple(ply_analysis))
    black_accuracy = evaluate_accuracy(tuple(ply_analysis))

    game_analysis = GameAnalysis(
        mainline=record,
        ply_analyses=tuple(ply_analysis),
        white_accuracy=white_accuracy,
        black_accuracy=black_accuracy,
    )

    return game_analysis
