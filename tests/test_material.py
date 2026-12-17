import chess

from reassess.imbalances.material import analyze_material, count_material
from reassess.models import ImbalanceCategory, ImbalanceImpact


def _play(fen: str, *ucis: str) -> tuple[chess.Board, chess.Board]:
    board_before = chess.Board(fen)
    board_after = board_before.copy()
    for uci in ucis:
        board_after.push(chess.Move.from_uci(uci))
    return board_before, board_after


class TestAnalyzeMaterial:
    def test_count_material_starting_position(self) -> None:
        assert count_material(chess.Board()) == 0

    def test_clean_material_gain(self) -> None:
        # White knight captures undefended black bishop on c6
        fen = "4k3/8/2b5/8/3N4/8/8/4K3 w - - 0 1"
        before, after = _play(fen, "d4c6")

        notes = analyze_material(before, after)

        assert len(notes) == 1
        assert notes[0].category == ImbalanceCategory.MATERIAL
        assert notes[0].code == "material_gain"
        assert notes[0].impact == ImbalanceImpact.POSITIVE
        assert notes[0].details == {"piece": "bishop", "delta": 3}

    def test_clean_material_loss(self) -> None:
        board_before = chess.Board("4k3/8/8/8/8/3R4/8/4K3 w - - 0 1")
        board_after = chess.Board("4k3/8/8/8/8/8/8/4K3 b - - 0 1")

        notes = analyze_material(board_before, board_after)

        assert len(notes) == 1
        assert notes[0].code == "material_lost"
        assert notes[0].impact == ImbalanceImpact.NEGATIVE
        assert notes[0].details == {"piece": "rook", "delta": -5}

    def test_unequal_trade_lost(self) -> None:
        # White captures pawn on d5 with rook, Black recaptures rook with pawn
        fen = "4k3/8/2p5/3p4/8/3R4/8/4K3 w - - 0 1"
        before, after = _play(fen, "d3d5", "c6d5")

        notes = analyze_material(before, after)

        assert len(notes) == 1
        assert notes[0].code == "unequal_trade_lost"
        assert notes[0].impact == ImbalanceImpact.NEGATIVE
        assert notes[0].details == {"delta": -4}

    def test_exchange_won_and_lost(self) -> None:
        # White knight on d4 takes Black rook on c6, Black pawn? No, net rook +1, knight -1:
        # White knight takes rook on c6, Black bishop takes knight on c6.
        fen = "4k3/1b6/2r5/8/3N4/8/8/4K3 w - - 0 1"
        before, after = _play(fen, "d4c6", "b7c6")

        notes = analyze_material(before, after)
        assert len(notes) == 1
        assert notes[0].code == "exchange_won"
        assert notes[0].impact == ImbalanceImpact.POSITIVE
        assert notes[0].details == {"delta": 2}

        # White rook takes Black bishop on c6, Black knight takes rook on c6 -> exchange_lost
        fen_loss = "1n2k3/8/2b5/8/8/2R5/8/4K3 w - - 0 1"
        before_l, after_l = _play(fen_loss, "c3c6", "b8c6")

        notes_l = analyze_material(before_l, after_l)
        assert len(notes_l) == 1
        assert notes_l[0].code == "exchange_lost"
        assert notes_l[0].impact == ImbalanceImpact.NEGATIVE
        assert notes_l[0].details == {"delta": -2}

    def test_pawn_promotion(self) -> None:
        fen = "4k3/P7/8/8/8/8/8/4K3 w - - 0 1"
        before, after = _play(fen, "a7a8q")

        notes = analyze_material(before, after)

        assert len(notes) == 1
        assert notes[0].code == "promotion"
        assert notes[0].impact == ImbalanceImpact.POSITIVE
        assert notes[0].details == {"promoted_to": "queen", "delta": 8}

        before_n, after_n = _play(fen, "a7a8n")
        notes_n = analyze_material(before_n, after_n)
        assert len(notes_n) == 1
        assert notes_n[0].code == "promotion"
        assert notes_n[0].details == {"promoted_to": "knight", "delta": 2}
