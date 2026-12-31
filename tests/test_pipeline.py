import chess
import pytest

from reassess import pipeline
from reassess.engines.models import MoveClass, StockfishLayer
from reassess.games import GameHeaders, GameRecord, parse_pgn
from reassess.pipeline import analyze_game
from reassess.tactics.analyzer import analyze_tactics, get_board_after
from reassess.tactics.models import TacticalCategory, TacticalImpact


class TestGetBoardAfter:
    def test_empty_or_none_line_returns_copy(self) -> None:
        board = chess.Board()
        after_none = get_board_after(board, None)
        after_empty = get_board_after(board, ())

        assert after_none.fen() == board.fen()
        assert after_empty.fen() == board.fen()
        assert after_none is not board
        assert after_empty is not board

    def test_pushes_tactical_moves_and_stops_on_illegal_or_quiet(self) -> None:
        board = chess.Board("rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2")
        original_fen = board.fen()

        after = get_board_after(board, ("e4d5", "d8d5", "e1e8", "b1c3"))
        assert board.fen() == original_fen
        assert after.move_stack == [chess.Move.from_uci("e4d5"), chess.Move.from_uci("d8d5")]

        quiet = get_board_after(board, ("e4d5", "g8f6", "d5c6"))
        assert quiet.move_stack == [chess.Move.from_uci("e4d5")]


class TestImbalancePipeline:
    def test_empty_record_returns_empty_tuple(self) -> None:
        record = GameRecord(headers=GameHeaders(), plies=())
        assert analyze_tactics(record, best_pv=()) == ()

    def test_equal_queen_trade_along_best_pv_emits_no_material_notes(self) -> None:
        # 1. Qxd8+ with best_pv=("e8d8",) (Kxd8): equal queen trade
        fen = "rnbqkbnr/ppp2ppp/8/8/3Q4/8/PPP2PPP/RNB1KBNR w KQkq - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Qxd8+ *\n')

        layers = analyze_tactics(record, best_pv=(("e8d8",),))

        assert len(layers) == 1
        material_notes = [
            note for note in layers[0].notes if note.category == TacticalCategory.MATERIAL
        ]
        assert material_notes == []

    def test_multi_capture_along_best_pv_reports_net_material(self) -> None:
        # On e5: 1. Nxe5 followed by best_pv 1... Nxe5 2. Bxe5 (net +1 pawn)
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/3BP3/5N2/PPPP1PPP/RN1QK2R w KQkq - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Nxe5 *\n')

        layers = analyze_tactics(record, best_pv=(("c6e5", "d4e5"),))

        assert len(layers) == 1
        first_material = [n for n in layers[0].notes if n.category == TacticalCategory.MATERIAL]
        assert len(first_material) == 1
        assert first_material[0].code == "material_gain"
        assert first_material[0].impact == TacticalImpact.POSITIVE
        assert first_material[0].details == {"piece": "pawn", "delta": 1}

    def test_missing_best_pv_entry_falls_back_to_ply_fen_after(self) -> None:
        # White captures a free pawn with 1. Nxe5, and best_pv is shorter than plies
        fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Nxe5 Nc6 *\n')

        layers = analyze_tactics(record, best_pv=())

        assert len(layers) == 2
        first_material = [n for n in layers[0].notes if n.category == TacticalCategory.MATERIAL]
        assert len(first_material) == 1
        assert first_material[0].code == "material_gain"
        assert first_material[0].details == {"piece": "pawn", "delta": 1}


class TestAnalyzeGame:
    def test_precomputed_sf_skips_stockfish_and_wires_bad_plies(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # 1. Re5?? hangs the rook to 1... Nxe5
        fen = "4k3/8/2n5/8/8/8/8/4R1K1 w - - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Re5 *\n')

        def fail_sf(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("analyze_stockfish should not be called when precomputed_sf given")

        def missing_maia(*_args: object, **_kwargs: object) -> None:
            raise ImportError("maia3 not installed")

        monkeypatch.setattr(pipeline, "analyze_stockfish", fail_sf)
        monkeypatch.setattr(pipeline, "analyze_maia", missing_maia)

        precomputed = (
            StockfishLayer(
                ply_number=1,
                eval_before=0,
                eval_after=-400,
                cp_loss=400,
                win_loss=30.0,
                refuting_moves=("c6e5",),
                best_pv=("c6e5",),
                best_move="e1e2",
            ),
        )

        result = analyze_game(record, precomputed_sf=precomputed)

        assert len(result.ply_analyses) == 1
        pa = result.ply_analyses[0]
        assert pa.engine == precomputed[0]
        assert pa.human is None
        assert pa.classification == MoveClass.BLUNDER
        assert pa.tactics is not None
        assert any(n.code == "allows_material_gain" for n in pa.tactics.refutation_notes)
