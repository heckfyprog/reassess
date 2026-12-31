import chess
import chess.engine
import pytest

from reassess.engines import stockfish
from reassess.engines.models import PositionEval
from reassess.engines.stockfish import (
    MATE_SCORE,
    analyze_stockfish,
    build_stockfish_layer,
    calc_losses,
    cp_to_win_percent,
)
from reassess.games import GameHeaders, GameRecord, parse_pgn


class TestCpToWinPercent:
    def test_zero_cp_is_fifty_percent(self) -> None:
        assert cp_to_win_percent(0) == pytest.approx(50.0)

    def test_large_advantage_approaches_hundred(self) -> None:
        assert cp_to_win_percent(2000) > 99.9
        assert cp_to_win_percent(MATE_SCORE) == pytest.approx(100.0)

    @pytest.mark.parametrize("cp", [50, 150, 400, 900, 2000])
    def test_symmetry_for_negative_values(self, cp: int) -> None:
        assert cp_to_win_percent(cp) + cp_to_win_percent(-cp) == pytest.approx(100.0)


class TestCalcLosses:
    def test_equal_positions_zero_loss(self) -> None:
        assert calc_losses(0, 0, white=True) == (0, 0.0)
        assert calc_losses(0, 0, white=False) == (0, 0.0)

    def test_improving_position_clamps_loss_to_zero(self) -> None:
        assert calc_losses(0, 200, white=True) == (0, 0.0)
        assert calc_losses(0, -200, white=False) == (0, 0.0)

    def test_white_drop_from_plus_900_to_equal(self) -> None:
        cp_loss, win_loss = calc_losses(900, 0, white=True)
        expected_win = round(cp_to_win_percent(900) - 50.0, 2)
        assert cp_loss == 900
        assert win_loss == expected_win
        assert win_loss > 40.0

    def test_black_drop_from_minus_900_to_equal(self) -> None:
        cp_loss, win_loss = calc_losses(-900, 0, white=False)
        expected_win = round((100.0 - cp_to_win_percent(-900)) - 50.0, 2)
        assert cp_loss == 900
        assert win_loss == expected_win
        assert win_loss > 40.0

    def test_mate_scores_for_white_and_black(self) -> None:
        cp_loss_w, win_loss_w = calc_losses(MATE_SCORE, 0, white=True)
        assert cp_loss_w == MATE_SCORE
        assert win_loss_w == pytest.approx(50.0)

        cp_loss_b, win_loss_b = calc_losses(-MATE_SCORE, MATE_SCORE, white=False)
        assert cp_loss_b == 2 * MATE_SCORE
        assert win_loss_b == pytest.approx(100.0)


class TestAnalyzeStockfish:
    def test_empty_game_record_does_not_spawn_engine(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fail_popen(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("SimpleEngine.popen_uci should not be called for empty game")

        monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", fail_popen)
        record = GameRecord(headers=GameHeaders(), plies=())

        assert analyze_stockfish(record) == ()

    def test_uses_eval_pv_and_overrides_from_refuting_moves_when_available(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = parse_pgn("1. e4 e5 *\n")

        class DummyEngine:
            def __enter__(self) -> "DummyEngine":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

        eval_results = iter(
            [
                (20, ("e2e4",)),  # initial position before ply 1
                (15, ("e7e5", "g1f3")),  # after 1. e4 (small win_loss)
                (500, ("d1h5",)),  # after 1... e5 (large win_loss for black)
            ]
        )
        refuting_calls: list[str] = []

        def fake_eval_fen(
            _sf: object, _fen: str, _limit: chess.engine.Limit
        ) -> tuple[int, tuple[str, ...]]:
            return next(eval_results)

        def fake_find_refuting(
            _sf: object,
            fen_after: str,
            _eval_before: int,
            _win_loss: float,
            _is_white: bool,
            _limit: chess.engine.Limit,
        ) -> tuple[tuple[str, ...], tuple[str, ...]]:
            refuting_calls.append(fen_after)
            return (("d1h5", "g7g6"), ("d1h5", "g7g6", "h5e5"))

        monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", lambda _path: DummyEngine())
        monkeypatch.setattr(stockfish, "_eval_fen", fake_eval_fen)
        monkeypatch.setattr(stockfish, "_find_refuting_moves", fake_find_refuting)

        layers = analyze_stockfish(record, depth=6)

        assert len(layers) == 2
        assert len(refuting_calls) == 1
        assert layers[0].best_pv == ("e7e5", "g1f3")
        assert layers[0].refuting_moves == ()
        assert layers[1].best_pv == ("d1h5", "g7g6", "h5e5")
        assert layers[1].refuting_moves == ("d1h5", "g7g6")

    def test_clears_refuting_moves_when_mpv_returns_empty_best_pv(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = parse_pgn("1. e4 *\n")

        class DummyEngine:
            def __enter__(self) -> "DummyEngine":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

        eval_results = iter(
            [
                (20, ("e2e4",)),
                (-500, ("e7e5", "g1f3")),
            ]
        )

        monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", lambda _path: DummyEngine())
        monkeypatch.setattr(stockfish, "_eval_fen", lambda _sf, _fen, _limit: next(eval_results))
        monkeypatch.setattr(
            stockfish,
            "_find_refuting_moves",
            lambda *_args: (("d7d5",), ()),
        )

        layers = analyze_stockfish(record, depth=6)

        assert len(layers) == 1
        assert layers[0].best_pv == ("e7e5", "g1f3")
        assert layers[0].refuting_moves == ()


class TestBuildStockfishLayer:
    def test_empty_game_and_length_mismatch(self) -> None:
        empty = GameRecord(headers=GameHeaders(), plies=())
        assert build_stockfish_layer(empty, []) == ()

        record = parse_pgn("1. e4 e5 *\n")
        with pytest.raises(ValueError, match="Expected 3 position evals, got 2"):
            build_stockfish_layer(record, [PositionEval(0), PositionEval(0)])

    def test_playing_engine_best_move_zeroes_loss(self) -> None:
        record = parse_pgn("1. e4 *\n")
        evals = [
            PositionEval(eval_cp=100, best_pv=("e2e4", "e7e5")),
            PositionEval(eval_cp=-50, best_pv=("e7e5",)),
        ]

        layers = build_stockfish_layer(record, evals)

        assert len(layers) == 1
        assert layers[0].cp_loss == 0
        assert layers[0].win_loss == 0.0
        assert layers[0].best_pv == ()
        assert layers[0].best_move is None

    def test_sanitizes_pv_refuting_and_best_move_on_inaccuracy(self) -> None:
        record = parse_pgn("1. f3 *\n")
        evals = [
            PositionEval(eval_cp=20, best_pv=("e2e4", "e7e5")),
            PositionEval(
                eval_cp=-200,
                best_pv=("e7e5", "illegal", "g1f3"),
                refuting_moves=("e7e5", "bad", "e7e5", "d7d5"),
            ),
        ]

        layers = build_stockfish_layer(record, evals)

        assert len(layers) == 1
        layer = layers[0]
        assert layer.win_loss > 0.0
        assert layer.best_move == "e2e4"
        assert layer.best_pv == ("e7e5",)
        assert layer.refuting_moves == ("e7e5", "d7d5")

    def test_refuting_falls_back_to_best_pv_first_move(self) -> None:
        record = parse_pgn("1. f3 *\n")
        evals = [
            PositionEval(eval_cp=20, best_pv=("e2e4",)),
            PositionEval(eval_cp=-200, best_pv=("e7e5", "g2g4"), refuting_moves=()),
        ]

        layers = build_stockfish_layer(record, evals)

        assert layers[0].refuting_moves == ("e7e5",)

    def test_terminal_checkmate_and_stalemate_override_eval_after(self) -> None:
        # Fool's mate: 1. f3 e5 2. g4 Qh4#
        mate_record = parse_pgn("1. f3 e5 2. g4 Qh4# *\n")
        mate_evals = [PositionEval(0) for _ in range(5)]
        mate_layers = build_stockfish_layer(mate_record, mate_evals)
        assert mate_layers[-1].eval_after == -MATE_SCORE

        # Stalemate: 1. Qg6 (black king h8 stalemated)
        stale_fen = "7k/5K2/8/8/8/8/8/6Q1 w - - 0 1"
        stale_record = parse_pgn(f'[FEN "{stale_fen}"]\n\n1. Qg6 *\n')
        stale_layers = build_stockfish_layer(
            stale_record,
            [PositionEval(900), PositionEval(900)],
        )
        assert stale_layers[0].eval_after == 0
