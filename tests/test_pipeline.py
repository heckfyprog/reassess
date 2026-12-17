from reassess.games import parse_pgn
from reassess.imbalances.pipeline import analyze_imbalances
from reassess.models import GameHeaders, GameRecord, ImbalanceCategory, ImbalanceImpact


class TestImbalancePipeline:
    def test_empty_record_returns_empty_tuple(self) -> None:
        record = GameRecord(headers=GameHeaders(), plies=())
        assert analyze_imbalances(record) == ()

    def test_equal_queen_trade_emits_no_material_notes(self) -> None:
        # 1. Qxd8+ Kxd8: queen trade on d8
        fen = "rnbqkbnr/ppp2ppp/8/8/3Q4/8/PPP2PPP/RNB1KBNR w KQkq - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Qxd8+ Kxd8 *\n')

        layers = analyze_imbalances(record)

        assert len(layers) == 2
        material_notes = [
            note
            for layer in layers
            for note in layer.notes
            if note.category == ImbalanceCategory.MATERIAL
        ]
        assert material_notes == []

    def test_same_square_multi_capture_reports_net_on_initiating_ply(self) -> None:
        # On e5: 1. Nxe5 Nxe5 2. Bxe5 (net +1 pawn)
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/3BP3/5N2/PPPP1PPP/RN1QK2R w KQkq - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Nxe5 Nxe5 2. Bxe5 *\n')

        layers = analyze_imbalances(record)

        assert len(layers) == 3
        first_material = [n for n in layers[0].notes if n.category == ImbalanceCategory.MATERIAL]
        assert len(first_material) == 1
        assert first_material[0].code == "material_gain"
        assert first_material[0].impact == ImbalanceImpact.POSITIVE
        assert first_material[0].details == {"piece": "pawn", "delta": 1}

        assert layers[1].notes == ()
        assert layers[2].notes == ()
