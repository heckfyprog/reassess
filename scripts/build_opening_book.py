import csv
import gzip
import io
import json
import urllib.request
from pathlib import Path

import chess
import chess.pgn

BASE_URL = "https://raw.githubusercontent.com/lichess-org/chess-openings/master/{}.tsv"
OUT_PATH = Path("src/reassess/engines/data/openings.json.gz")


def main() -> None:
    rows: list[tuple[int, str, str, list[chess.Move]]] = []

    for vol in "abcde":
        with urllib.request.urlopen(BASE_URL.format(vol)) as resp:
            text = resp.read().decode("utf-8")
        for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
            game = chess.pgn.read_game(io.StringIO(row["pgn"]))
            if game is None:
                continue
            moves = list(game.mainline_moves())
            rows.append((len(moves), row["eco"], row["name"], moves))

    rows.sort(key=lambda r: r[0])
    book: dict[str, list[str]] = {}

    for _, eco, name, moves in rows:
        board = chess.Board()
        for move in moves:
            board.push(move)
            key = " ".join(board.fen().split()[:4])
            book.setdefault(key, [eco, name])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT_PATH, "wt", encoding="utf-8") as fh:
        json.dump(book, fh, separators=(",", ":"), ensure_ascii=False)

    print(f"Saved {len(book)} positions -> {OUT_PATH} ({OUT_PATH.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
