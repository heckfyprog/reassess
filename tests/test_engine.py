import chess
import pytest

from reassess import pipeline
from reassess.engines.models import DEFAULT_ELO, MaiaLayer, MoveClass, StockfishLayer
from reassess.engines.scoring import calc_practical_loss, classify_move, maia_weight
from reassess.games import GameHeaders, GameRecord, parse_pgn
from reassess.pipeline import analyze_game
from reassess.strategy.models import StrategyLayer
from reassess.tactics.models import (
    TacticalCategory,
    TacticalImpact,
    TacticalLayer,
    TacticalNote,
)


class TestPracticalLossAndClassification:
    def test_maia_weight_uses_default_when_elo_none(self) -> None:
        assert maia_weight(None) == maia_weight(DEFAULT_ELO)
        assert maia_weight(200) == 0.463
        assert maia_weight(3500) == 0.513

    def test_calc_practical_loss_clamps_and_falls_back(self) -> None:
        assert calc_practical_loss(0.0, 0.9, 1500) == 0.0
        assert calc_practical_loss(12.345, None, 1500) == 12.35
        assert calc_practical_loss(10.0, 1.5, 1200) == 10.0
        assert calc_practical_loss(20.0, 0.75, 1500) == 20.0
        assert calc_practical_loss(20.0, 0.0, 2300) == 10.0
        assert calc_practical_loss(10.0, 0.0, 2300) == 5.0

    @pytest.mark.parametrize(
        ("loss", "is_forced", "expected"),
        [
            (0.0, False, MoveClass.GOOD),
            (4.99, False, MoveClass.GOOD),
            (5.0, False, MoveClass.INACCURACY),
            (9.99, False, MoveClass.INACCURACY),
            (10.0, False, MoveClass.MISTAKE),
            (19.99, False, MoveClass.MISTAKE),
            (20.0, False, MoveClass.BLUNDER),
            (25.0, True, MoveClass.FORCED),
        ],
    )
    def test_classify_move_thresholds(
        self, loss: float, is_forced: bool, expected: MoveClass
    ) -> None:
        assert classify_move(loss, is_forced=is_forced) == expected


class TestAnalyzeGameOrchestrator:
    def test_layer_assembly_and_low_maia_prob_keeps_move_good(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = parse_pgn('[WhiteElo "1400"]\n[BlackElo "1200"]\n\n1. e4 e5 *\n')

        sf_layers = (
            StockfishLayer(
                ply_number=1,
                eval_before=20,
                eval_after=-120,
                cp_loss=140,
                win_loss=7.0,
                refuting_moves=("d7d5",),
                best_pv=("d7d5",),
            ),
            StockfishLayer(
                ply_number=2,
                eval_before=-120,
                eval_after=-120,
                cp_loss=0,
                win_loss=0.0,
            ),
        )
        maia_layers = (
            MaiaLayer(ply_number=1, opponent_elo=1200, refutation_prob=0.05),
            MaiaLayer(ply_number=2, opponent_elo=1400, refutation_prob=None),
        )
        tactics_layers = (
            TacticalLayer(
                ply_number=1,
                notes=(
                    TacticalNote(
                        category=TacticalCategory.MATERIAL,
                        code="test_note",
                        impact=TacticalImpact.NEUTRAL,
                    ),
                ),
            ),
            TacticalLayer(ply_number=2),
        )
        strategy_layers = (
            StrategyLayer(ply_number=1),
            StrategyLayer(ply_number=2),
        )

        captured_refuting: dict[int, tuple[str, ...]] = {}
        captured_best_pv: tuple[tuple[str, ...], ...] = ()

        def fake_sf(_record: GameRecord, depth: int = 12) -> tuple[StockfishLayer, ...]:
            assert depth == 8
            return sf_layers

        def fake_maia(
            _record: GameRecord,
            refuting_by_ply: dict[int, tuple[str, ...]] | None = None,
            played_prob_plies: set[int] | None = None,
        ) -> tuple[MaiaLayer, ...]:
            assert refuting_by_ply is not None
            assert played_prob_plies == set()
            captured_refuting.update(refuting_by_ply)
            return maia_layers

        def fake_tactics(
            _record: GameRecord,
            best_pv: tuple[tuple[str, ...], ...] = (),
            bad_plies: set[int] | None = None,
        ) -> tuple[TacticalLayer, ...]:
            nonlocal captured_best_pv
            captured_best_pv = best_pv
            assert bad_plies == set()
            return tactics_layers

        monkeypatch.setattr(pipeline, "analyze_stockfish", fake_sf)
        monkeypatch.setattr(pipeline, "analyze_maia", fake_maia)
        monkeypatch.setattr(pipeline, "analyze_tactics", fake_tactics)
        monkeypatch.setattr(pipeline, "analyze_strategy", lambda _rec: strategy_layers)
        monkeypatch.setattr(pipeline, "is_book_position", lambda _fen: False)

        analysis = analyze_game(record, depth=8)

        assert captured_refuting == {1: ("d7d5",)}
        assert captured_best_pv == (("d7d5",), ())
        assert len(analysis.ply_analyses) == 2

        ply1, ply2 = analysis.ply_analyses
        assert ply1.engine == sf_layers[0]
        assert ply1.human == maia_layers[0]
        assert ply1.tactics is not None
        assert ply1.tactics.notes == tactics_layers[0].notes
        assert ply1.tactics.refutation_notes == ()
        assert ply1.strategy == strategy_layers[0]
        assert ply1.practical_loss == calc_practical_loss(7.0, 0.05, 1200)
        assert ply1.practical_loss < 5.0
        assert ply1.classification == MoveClass.GOOD

        assert ply2.practical_loss == 0.0
        assert ply2.classification == MoveClass.GOOD

    def test_graceful_fallback_when_maia_raises_import_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # White blunders a queen on ply 1 (1. Qh5??), Black's best_pv captures it (Nxh5 or ...g6).
        board = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 2")
        record = parse_pgn(
            f'[FEN "{board.fen()}"]\n[WhiteElo "1500"]\n[BlackElo "1500"]\n\n2. Nxe5 Qe7 *\n'
        )
        # Keep only the first ply for a focused test where best_pv captures material
        single_ply_record = GameRecord(headers=GameHeaders(), plies=(record.plies[0],))

        sf_layers = (
            StockfishLayer(
                ply_number=1,
                eval_before=50,
                eval_after=-800,
                cp_loss=850,
                win_loss=25.0,
                refuting_moves=("d8e7",),
                best_pv=("d8e7", "e5f3", "e7e4"),
            ),
        )

        def raise_import_error(*_args: object, **_kwargs: object) -> tuple[MaiaLayer, ...]:
            raise ImportError("torch not installed")

        def fake_tactics(
            _record: GameRecord,
            best_pv: tuple[tuple[str, ...], ...] = (),
            bad_plies: set[int] | None = None,
        ) -> tuple[TacticalLayer, ...]:
            assert best_pv == (("d8e7", "e5f3", "e7e4"),)
            assert bad_plies == {1}
            return (TacticalLayer(ply_number=1),)

        monkeypatch.setattr(pipeline, "analyze_stockfish", lambda _rec, depth=12: sf_layers)
        monkeypatch.setattr(pipeline, "analyze_maia", raise_import_error)
        monkeypatch.setattr(pipeline, "analyze_tactics", fake_tactics)
        monkeypatch.setattr(
            pipeline, "analyze_strategy", lambda _rec: (StrategyLayer(ply_number=1),)
        )

        analysis = analyze_game(single_ply_record)

        assert len(analysis.ply_analyses) == 1
        ply1 = analysis.ply_analyses[0]
        assert ply1.human is None
        assert ply1.practical_loss == 25.0
        assert ply1.classification == MoveClass.BLUNDER
        assert ply1.tactics is not None
        assert ply1.tactics.notes == ()
