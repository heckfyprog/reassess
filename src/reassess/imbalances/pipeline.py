import chess

from reassess.imbalances.material import analyze_material
from reassess.imbalances.minor_pieces import analyze_minor_pieces
from reassess.models import GameRecord, ImbalanceLayer, ImbalanceNote


def analyze_imbalances(record: GameRecord) -> tuple[ImbalanceLayer, ...]:
    if not record.plies:
        return ()

    analysis: list[ImbalanceLayer] = []

    for ply in record.plies:
        board_before = chess.Board(ply.fen_before)
        board_after = chess.Board(ply.fen_after)

        notes: list[ImbalanceNote] = []

        material_analysis = analyze_material(board_before, board_after)
        if material_analysis is not None:
            notes.append(material_analysis)

        minor_pieces_analysis = analyze_minor_pieces(board_before, board_after)
        notes.extend(minor_pieces_analysis)

        analysis.append(ImbalanceLayer(ply_number=ply.number, notes=tuple(notes)))
        board_after = board_before

    return tuple(analysis)
