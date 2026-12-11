import chess

from reassess.imbalances.material import analyze_material
from reassess.models import GameRecord, ImbalanceLayer, ImbalanceNote


def analyze_imbalances(record: GameRecord) -> tuple[ImbalanceLayer, ...]:
    if not record.plies:
        return ()

    analysis: list[ImbalanceLayer] = []

    for ply in record.plies:
        board_before = chess.Board(ply.fen_before)
        board_after = chess.Board(ply.fen_after)

        notes: list[ImbalanceNote] = []

        material = analyze_material(board_before, board_after)
        if material is not None:
            notes.append(material)

        analysis.append(ImbalanceLayer(ply_number=ply.number, notes=tuple(notes)))
        board_after = board_before

    return tuple(analysis)
