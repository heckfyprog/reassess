import chess
import chess.engine

from reassess.models import GameRecord, MaiaLayer

MODEL = "maia3-5m"
DEFAULT_ELO = 1500


def analyze_maia(game_record: GameRecord) -> tuple[MaiaLayer, ...]:
    analysis: list[MaiaLayer] = []

    base_elo = DEFAULT_ELO
    board = chess.Board()
    limit = chess.engine.Limit(nodes=1)

    with chess.engine.SimpleEngine.popen_uci(
        [
            "maia3-uci",
            "--model",
            MODEL,
            "--use-uci-history",
            "--elo",
            str(base_elo),
        ],
        timeout=60.0,
    ) as maia:
        for ply in game_record.plies:
            board.push_uci(ply.uci)
            opp_elo = (
                game_record.headers.black_elo if ply.is_white else game_record.headers.white_elo
            )

            if board.is_game_over():
                analysis.append(
                    MaiaLayer(
                        ply_number=ply.number,
                        opponent_elo=opp_elo,
                        refutation_prob=0.0,
                    )
                )
                continue

            info = maia.analyse(board, limit)
            wdl = info.get("wdl")
            pov_score = info.get("score")

            if wdl is not None:
                prob = round(wdl.pov(board.turn).expectation(), 4)
            elif pov_score is not None:
                cp = pov_score.pov(board.turn).score(mate_score=10000) or 0
                prob = round(1.0 / (1.0 + 10.0 ** (-cp / 400.0)), 4)
            else:
                prob = 0.0

            analysis.append(
                MaiaLayer(
                    ply_number=ply.number,
                    opponent_elo=opp_elo,
                    refutation_prob=prob,
                )
            )

    return tuple(analysis)
