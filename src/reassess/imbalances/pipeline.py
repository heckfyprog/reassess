import chess

from reassess.imbalances.material import analyze_material
from reassess.models import GameRecord, ImbalanceLayer, ImbalanceNote


def analyze_imbalances(record: GameRecord) -> tuple[ImbalanceLayer, ...]:
    if record.plies is None:
        return ()

    analysis: list[ImbalanceLayer] = []

    fen_before = record.plies[0].fen_before
    for _i, ply in enumerate(record.plies):
        fen_after = ply.fen_after

        board_before = chess.Board(fen_before)
        board_after = chess.Board(fen_after)

        notes: list[ImbalanceNote] = []

        material = analyze_material(board_before, board_after)
        if material is not None:
            notes.append(material)

        analysis.append(ImbalanceLayer(ply_number=ply.number, notes=tuple(notes)))
        fen_before = fen_after

    return tuple(analysis)
