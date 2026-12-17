import chess.engine
import pytest

from reassess.models import GameHeaders, GameRecord
from reassess.stockfish import (
    MATE_SCORE,
    analyze_stockfish,
    calc_losses,
    cp_to_win_percent,
)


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
