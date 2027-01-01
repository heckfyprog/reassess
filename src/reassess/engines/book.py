import gzip
import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

import chess


@dataclass(frozen=True, slots=True)
class OpeningInfo:
    eco: str
    name: str


def position_key(fen: str) -> str:
    return " ".join(fen.split()[:4])


STARTING_KEY = position_key(chess.STARTING_FEN)


@lru_cache(maxsize=1)
def _load_book() -> dict[str, tuple[str, str]]:
    resource = files("reassess.engines") / "data" / "openings.json.gz"
    if not resource.is_file():
        return {}
    with gzip.open(resource.open("rb"), "rt", encoding="utf-8") as fh:
        raw: dict[str, list[str]] = json.load(fh)
    return {k: (v[0], v[1]) for k, v in raw.items()}


def lookup_opening(fen: str) -> OpeningInfo | None:
    entry = _load_book().get(position_key(fen))
    return OpeningInfo(eco=entry[0], name=entry[1]) if entry is not None else None


def is_book_position(fen: str) -> bool:
    return position_key(fen) in _load_book()
