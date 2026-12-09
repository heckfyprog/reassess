import os

from reassess.models import GameRecord, StockfishLayer

STOCKFISH_PATH = os.getenv("STOCKFISH_PATH", "stockfish")


def analyze_stockfish(game: GameRecord) -> tuple[StockfishLayer, ...]:
    analysis: list[StockfishLayer] = []

    return tuple(analysis)
