import chess
import chess.engine
import pytest

from reassess.engines import stockfish
from reassess.engines.models import PositionEval, PvLine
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

    def test_uses_multipv2_and_refines_candidates_with_multipv3(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = parse_pgn("1. e4 e5 *\n")

        class DummyEngine:
            def __enter__(self) -> "DummyEngine":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

        pass1_results = iter(
            [
                PositionEval(
                    eval_cp=20,
                    best_pv=("e2e4",),
                    lines=(PvLine(20, ("e2e4",)), PvLine(15, ("d2d4",))),
                ),
                PositionEval(
                    eval_cp=15,
                    best_pv=("c7c5", "g1f3"),
                    lines=(PvLine(15, ("c7c5", "g1f3")), PvLine(20, ("e7e6",))),
                ),
                PositionEval(
                    eval_cp=500,
                    best_pv=("d1h5",),
                    lines=(PvLine(500, ("d1h5",)), PvLine(420, ("g1f3",))),
                ),
            ]
        )
        mpv3_calls: list[str] = []

        def fake_eval_fen(
            _sf: object,
            board: chess.Board,
            _limit: chess.engine.Limit,
            multipv: int = 2,
        ) -> PositionEval:
            if multipv == 3:
                mpv3_calls.append(board.fen())
                return PositionEval(
                    eval_cp=500,
                    best_pv=("d1h5", "g7g6", "h5e5"),
                    lines=(
                        PvLine(500, ("d1h5", "g7g6", "h5e5")),
                        PvLine(420, ("g1f3", "b8c6")),
                        PvLine(50, ("a2a3",)),
                    ),
                )
            return next(pass1_results)

        monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", lambda _path: DummyEngine())
        monkeypatch.setattr(stockfish, "_eval_fen", fake_eval_fen)

        layers = analyze_stockfish(record, depth=6)

        assert len(layers) == 2
        assert mpv3_calls == [record.plies[1].fen_after]
        assert layers[0].win_loss == 0.0
        assert layers[0].best_move == "e2e4"
        assert layers[0].best_pv == ("c7c5", "g1f3")
        assert layers[0].refuting_moves == ()
        assert layers[1].best_move == "c7c5"
        assert layers[1].best_pv == ("d1h5", "g7g6", "h5e5")
        assert layers[1].refuting_moves == ("d1h5", "g1f3")

    def test_keeps_pass1_eval_when_multipv3_returns_empty_lines(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        record = parse_pgn("1. e4 *\n")

        class DummyEngine:
            def __enter__(self) -> "DummyEngine":
                return self

            def __exit__(self, *_args: object) -> None:
                return None

        pass1_results = iter(
            [
                PositionEval(
                    eval_cp=20,
                    best_pv=("d2d4",),
                    lines=(PvLine(20, ("d2d4",)), PvLine(10, ("c2c4",))),
                ),
                PositionEval(
                    eval_cp=-500,
                    best_pv=("e7e5", "g1f3"),
                    lines=(PvLine(-500, ("e7e5", "g1f3")),),
                ),
            ]
        )

        def fake_eval_fen(
            _sf: object,
            _board: chess.Board,
            _limit: chess.engine.Limit,
            multipv: int = 2,
        ) -> PositionEval:
            if multipv == 3:
                return PositionEval(eval_cp=0)
            return next(pass1_results)

        monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", lambda _path: DummyEngine())
        monkeypatch.setattr(stockfish, "_eval_fen", fake_eval_fen)

        layers = analyze_stockfish(record, depth=6)

        assert len(layers) == 1
        assert layers[0].best_pv == ("e7e5", "g1f3")
        assert layers[0].refuting_moves == ("e7e5",)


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
        assert layers[0].best_move == "e2e4"
        assert layers[0].best_pv == ("e7e5",)
        assert layers[0].refuting_moves == ()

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

    def test_selects_refuting_moves_from_multipv_lines(self) -> None:
        record = parse_pgn("1. f3 *\n")
        evals = [
            PositionEval(eval_cp=20, best_pv=("e2e4",)),
            PositionEval(
                eval_cp=-400,
                lines=(
                    PvLine(-400, ("e7e5", "g2g4")),
                    PvLine(-330, ("d7d5", "e2e4")),
                    PvLine(-20, ("a7a6",)),
                ),
            ),
        ]

        layers = build_stockfish_layer(record, evals)

        assert layers[0].best_pv == ("e7e5", "g2g4")
        assert layers[0].refuting_moves == ("e7e5", "d7d5")

    def test_detects_sharp_position_from_multipv_gap(self) -> None:
        record = parse_pgn("1. e4 e5 *\n")
        evals = [
            PositionEval(
                eval_cp=250,
                best_pv=("e2e4",),
                lines=(PvLine(250, ("e2e4",)), PvLine(0, ("d2d4",))),
            ),
            PositionEval(
                eval_cp=0,
                best_pv=("e7e5",),
                lines=(PvLine(0, ("e7e5",)), PvLine(250, ("a7a6",))),
            ),
            PositionEval(eval_cp=0, best_pv=("g1f3",)),
        ]

        layers = build_stockfish_layer(record, evals)

        assert layers[0].second_eval_before == 0
        assert layers[0].pv_gap_win is not None
        assert layers[0].pv_gap_win > 20.0
        assert layers[0].is_sharp is True

        assert layers[1].second_eval_before == 250
        assert layers[1].pv_gap_win is not None
        assert layers[1].pv_gap_win > 20.0
        assert layers[1].is_sharp is True

    def test_sharpness_filters_already_won_and_hopeless_positions(self) -> None:
        record = parse_pgn("1. e4 *\n")
        won_evals = [
            PositionEval(
                eval_cp=MATE_SCORE,
                best_pv=("e2e4",),
                lines=(PvLine(MATE_SCORE, ("e2e4",)), PvLine(500, ("d2d4",))),
            ),
            PositionEval(eval_cp=MATE_SCORE),
        ]
        lost_evals = [
            PositionEval(
                eval_cp=-400,
                best_pv=("e2e4",),
                lines=(PvLine(-400, ("e2e4",)), PvLine(-MATE_SCORE, ("d2d4",))),
            ),
            PositionEval(eval_cp=-400),
        ]

        won = build_stockfish_layer(record, won_evals)[0]
        lost = build_stockfish_layer(record, lost_evals)[0]

        assert won.pv_gap_win is not None and won.pv_gap_win >= 12.0
        assert won.is_sharp is False
        assert lost.pv_gap_win is not None and lost.pv_gap_win >= 12.0
        assert lost.is_sharp is False

    def test_sharpness_ignores_obvious_recapture_on_same_square(self) -> None:
        record = parse_pgn("1. e4 d5 2. exd5 Qxd5 *\n")
        evals = [
            PositionEval(eval_cp=20, best_pv=("e2e4",)),
            PositionEval(eval_cp=20, best_pv=("d7d5",)),
            PositionEval(eval_cp=20, best_pv=("e4d5",)),
            PositionEval(
                eval_cp=0,
                best_pv=("d8d5",),
                lines=(PvLine(0, ("d8d5",)), PvLine(350, ("g8f6",))),
            ),
            PositionEval(eval_cp=0, best_pv=("b1c3",)),
        ]

        layers = build_stockfish_layer(record, evals)
        recapture = layers[3]

        assert recapture.best_move == "d8d5"
        assert recapture.pv_gap_win is not None and recapture.pv_gap_win >= 12.0
        assert recapture.is_sharp is False

    def test_forced_single_legal_move_is_not_sharp(self) -> None:
        record = parse_pgn('[FEN "7k/8/8/8/8/8/6P1/r6K w - - 0 1"]\n\n1. Kh2 *\n')
        evals = [
            PositionEval(
                eval_cp=-500,
                best_pv=("h1h2",),
                lines=(PvLine(-500, ("h1h2",)),),
            ),
            PositionEval(eval_cp=-500),
        ]

        layer = build_stockfish_layer(record, evals)[0]

        assert layer.second_eval_before is None
        assert layer.pv_gap_win is None
        assert layer.is_sharp is False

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
