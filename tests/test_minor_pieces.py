import chess
import pytest

from reassess.games import parse_pgn
from reassess.strategy.analyzer import analyze_strategy
from reassess.strategy.context import build_context
from reassess.strategy.imbalances.minor_pieces import analyze_minor_pieces
from reassess.strategy.imbalances.minor_pieces.bishops import _is_active_bishop, classify_bishops
from reassess.strategy.imbalances.minor_pieces.knights import classify_knights, is_knight_outpost
from reassess.strategy.models import ImbalanceCategory, ImbalanceImpact


def _play(fen: str, *ucis: str) -> tuple[chess.Board, chess.Board]:
    board_before = chess.Board(fen)
    board_after = board_before.copy()
    for uci in ucis:
        move = chess.Move.from_uci(uci)
        assert move in board_after.legal_moves, f"Illegal move {uci} in {board_after.fen()}"
        board_after.push(move)
    return board_before, board_after


class TestBishopPair:
    def test_bishop_pair_gained_via_underpromotion(self) -> None:
        # White has dark-squared bishop on c1 and promotes a7->a8=B (light-squared)
        fen = "4k3/P7/8/8/8/8/8/2B1K3 w - - 0 1"
        before, after = _play(fen, "a7a8b")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert any(
            n.category == ImbalanceCategory.MINOR_PIECES
            and n.code == "bishop_pair_gained"
            and n.impact == ImbalanceImpact.POSITIVE
            for n in notes
        )

    @pytest.mark.parametrize(
        ("fen", "color", "square", "expected"),
        [
            # Pins enemy knight on d7 to e8 king (own half, < 6 safe moves)
            ("4k3/3n4/8/8/B7/1P6/8/4K3 w - - 0 1", chess.WHITE, chess.A4, True),
            # High mobility on own half (>= 6 safe moves)
            ("4k3/8/8/8/8/8/8/2B1K3 w - - 0 1", chess.WHITE, chess.C1, True),
            # Opponent's half with >= 3 safe moves (White)
            ("4k3/8/8/B7/8/2P5/8/4K3 w - - 0 1", chess.WHITE, chess.A5, True),
            # Opponent's half with >= 3 safe moves (Black)
            ("4k3/8/2p5/8/b7/8/8/4K3 b - - 0 1", chess.BLACK, chess.A4, True),
            # Trapped on own half (< 6 safe moves, no pin)
            ("4k3/8/8/8/8/8/3P4/2B1K3 w - - 0 1", chess.WHITE, chess.C1, False),
            # Opponent's half, but < 3 safe moves (b6 covered by c7 pawn)
            ("4k3/2p5/8/B7/1P6/8/8/4K3 w - - 0 1", chess.WHITE, chess.A5, False),
        ],
    )
    def test_is_active_bishop(
        self,
        fen: str,
        color: chess.Color,
        square: chess.Square,
        expected: bool,
    ) -> None:
        board = chess.Board(fen)
        assert _is_active_bishop(build_context(board), square, color) is expected

    def test_bad_bishop_promoted_to_active_when_active_criteria_met(self) -> None:
        # Light bishop on b5 with light-square pawns on c4, e4 (x2), g2 (weight 4 >= 4),
        # but active on opponent's half -> classified as "active" instead of "bad".
        fen = "6k1/8/8/1B6/2P1P3/8/6P1/4K3 w - - 0 1"
        board = chess.Board(fen)

        assert classify_bishops(build_context(board), chess.WHITE) == {"light": "active"}

    def test_bishop_pair_lost_when_opponent_keeps_both_bishops(self) -> None:
        # White has B pair (c1, e4), Black has B pair (b7, f8) and knight on c6.
        # White plays Bxc6 Bxc6 (loses bishop pair while Black keeps both).
        fen = "4kb2/1b6/2n5/8/4B3/8/8/2B1K3 w - - 0 1"
        before, after = _play(fen, "e4c6", "b7c6")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert any(
            n.code == "bishop_pair_lost" and n.impact == ImbalanceImpact.NEGATIVE for n in notes
        )

    def test_won_bishop_pair(self) -> None:
        # White has B pair (c1, f1) + knight on d4; Black has B pair (c6, f8).
        # White plays Nxc6, Black recaptures dxc6 -> White keeps B pair, Black loses it.
        fen = "4kb2/3p4/2b5/8/3N4/8/8/2B1KB2 w - - 0 1"
        before, after = _play(fen, "d4c6", "d7c6")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert any(
            n.code == "won_bishop_pair" and n.impact == ImbalanceImpact.POSITIVE for n in notes
        )


class TestBishopClassificationAndTrades:
    def test_good_vs_bad_bishop_classification(self) -> None:
        # White dark bishop on c1 is blocked by dark pawns (d4, f4: weight 4, attacks < 7 -> bad).
        # Black light bishop on c8 has no light-square pawns -> good.
        fen = "2b1k3/8/8/8/3P1P2/8/1P6/2B1K3 w - - 0 1"
        board = chess.Board(fen)

        white_b = classify_bishops(build_context(board), chess.WHITE)
        black_b = classify_bishops(build_context(board), chess.BLACK)

        assert white_b == {"dark": "bad"}
        assert black_b == {"light": "good"}

    def test_favorable_and_unfavorable_bishop_trade(self) -> None:
        # White has a bad dark bishop on c3 (dark pawns d4, f4, b2: weight 5, attacks < 7 -> bad),
        # Black has a good dark bishop on a5 (no dark pawns), trading on a5 (Bxa5 Rxa5).
        fen = "r3k3/8/8/b7/3P1P2/2B5/1P6/4K3 w - - 0 1"
        before, after = _play(fen, "c3a5", "a8a5")

        notes = analyze_minor_pieces(build_context(before), build_context(after))
        trade_notes = [n for n in notes if n.code == "favorable_minor_trade"]
        assert len(trade_notes) == 1
        assert trade_notes[0].impact == ImbalanceImpact.POSITIVE
        assert trade_notes[0].details is not None
        assert trade_notes[0].details["my_type"] == "bad"
        assert trade_notes[0].details["opp_type"] == "good"

        # Black initiates trade of good bishop for White's bad bishop -> unfavorable (Bxc3+)
        fen_rev = "4k3/8/8/b7/3P1P2/2B5/1P6/2R1K3 b - - 0 1"
        before_r, after_r = _play(fen_rev, "a5c3", "c1c3")
        notes_r = analyze_minor_pieces(build_context(before_r), build_context(after_r))
        unfav = [n for n in notes_r if n.code == "unfavorable_minor_trade"]
        assert len(unfav) == 1
        assert unfav[0].impact == ImbalanceImpact.NEGATIVE


class TestKnightClassificationAndOutposts:
    @pytest.mark.parametrize(
        ("fen", "color", "square", "expected"),
        [
            # White knights by relative rank (no outpost)
            ("4k3/8/8/8/8/8/8/3NK3 w - - 0 1", chess.WHITE, chess.D1, "passive"),  # rel 0
            ("4k3/8/8/8/3N4/8/8/4K3 w - - 0 1", chess.WHITE, chess.D4, "passive"),  # rel 3
            ("4k3/8/8/3N4/8/8/8/4K3 w - - 0 1", chess.WHITE, chess.D5, "active"),  # rel 4
            ("4k3/8/3N4/8/8/8/8/4K3 w - - 0 1", chess.WHITE, chess.D6, "superior"),  # rel 5
            ("4k3/3N4/8/8/8/8/8/4K3 w - - 0 1", chess.WHITE, chess.D7, "winning"),  # rel 6
            # Black knights by relative rank (no outpost)
            ("3nk3/8/8/8/8/8/8/4K3 b - - 0 1", chess.BLACK, chess.D8, "passive"),  # rel 0
            ("4k3/8/8/3n4/8/8/8/4K3 b - - 0 1", chess.BLACK, chess.D5, "passive"),  # rel 3
            ("4k3/8/8/8/3n4/8/8/4K3 b - - 0 1", chess.BLACK, chess.D4, "active"),  # rel 4
            ("4k3/8/8/8/8/3n4/8/4K3 b - - 0 1", chess.BLACK, chess.D3, "superior"),  # rel 5
            ("4k3/8/8/8/8/8/3n4/4K3 b - - 0 1", chess.BLACK, chess.D2, "winning"),  # rel 6
        ],
    )
    def test_knight_classification_by_relative_rank_white_and_black(
        self,
        fen: str,
        color: chess.Color,
        square: chess.Square,
        expected: str,
    ) -> None:
        board = chess.Board(fen)
        assert classify_knights(build_context(board), color)[square] == expected

    def test_knight_outpost_requires_pawn_support_and_no_enemy_adj_pawns_ahead(self) -> None:
        # White knight on d5 supported by c4 pawn, no black pawns on c/e files ahead of rank 5
        supported_fen = "4k3/8/8/3N4/2P5/8/8/4K3 w - - 0 1"
        assert (
            is_knight_outpost(build_context(chess.Board(supported_fen)), chess.D5, chess.WHITE)
            is True
        )

        # Without pawn support -> not an outpost
        unsupported_fen = "4k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
        assert (
            is_knight_outpost(build_context(chess.Board(unsupported_fen)), chess.D5, chess.WHITE)
            is False
        )

        # With enemy pawn on e6 (adjacent file ahead) -> not an outpost
        attackable_fen = "4k3/8/4p3/3N4/2P5/8/8/4K3 w - - 0 1"
        assert (
            is_knight_outpost(build_context(chess.Board(attackable_fen)), chess.D5, chess.WHITE)
            is False
        )

    def test_quiet_move_to_outpost_emits_knight_outpost_note(self) -> None:
        # White knight moves Nf3 -> e5 supported by d4 pawn, no black pawns on d/f files ahead
        fen = "4k3/8/8/8/3P4/5N2/8/4K3 w - - 0 1"
        before, after = _play(fen, "f3e5")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        outpost_notes = [n for n in notes if n.code == "knight_outpost"]
        assert len(outpost_notes) == 1
        assert outpost_notes[0].impact == ImbalanceImpact.POSITIVE
        assert outpost_notes[0].details == {"square": "e5", "knight_type": "superior"}


class TestBishopVsKnightInOpenAndClosedCenters:
    def test_strong_bishop_for_strong_knight_in_open_center_is_unfavorable(self) -> None:
        # Open center: White good bishop on f1 captures Black active knight on c4; rook recaptures.
        fen = "2r1k3/8/8/8/2n5/8/8/4KB2 w - - 0 1"
        before, after = _play(fen, "f1c4", "c8c4")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert len(notes) == 1
        assert notes[0].code == "unfavorable_minor_trade"
        assert notes[0].impact == ImbalanceImpact.NEGATIVE
        assert notes[0].details is not None
        assert notes[0].details["center"] == "open"
        assert notes[0].details["my_piece"] == "light_bishop"
        assert notes[0].details["opp_piece"] == "knight"

    def test_strong_knight_for_strong_bishop_in_open_center_is_favorable(self) -> None:
        # Open center: White active knight on d5 captures Black good bishop on c7; rook recaptures.
        fen = "2r1k3/2b5/8/3N4/8/8/8/4K3 w - - 0 1"
        before, after = _play(fen, "d5c7", "c8c7")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert len(notes) == 1
        assert notes[0].code == "favorable_minor_trade"
        assert notes[0].impact == ImbalanceImpact.POSITIVE
        assert notes[0].details is not None
        assert notes[0].details["center"] == "open"
        assert notes[0].details["my_piece"] == "knight"
        assert notes[0].details["opp_piece"] == "dark_bishop"

    def test_weak_bishop_for_passive_knight_in_closed_center_is_favorable(self) -> None:
        # Closed center: locked pairs on d4/d5 and e4/e5.
        # White dark bishop on c3 (dark pawns on d4, f4; blocked on b2 -> "bad")
        # captures Black passive knight on a5, Black rook on a8 recaptures.
        fen = "r3k3/8/8/n2pp3/3PPP2/2B5/1P6/4K3 w - - 0 1"
        before, after = _play(fen, "c3a5", "a8a5")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert len(notes) == 1
        assert notes[0].code == "favorable_minor_trade"
        assert notes[0].impact == ImbalanceImpact.POSITIVE
        assert notes[0].details is not None
        assert notes[0].details["center"] == "closed"
        assert notes[0].details["my_piece"] == "dark_bishop"
        assert notes[0].details["my_type"] == "bad"
        assert notes[0].details["opp_piece"] == "knight"
        assert notes[0].details["opp_type"] == "passive"

    def test_passive_knight_for_bad_bishop_in_closed_center_is_unfavorable(self) -> None:
        # Reverse of above: Black's passive knight on b5 captures White's bad bishop on c3,
        # White rook on c1 recaptures.
        fen = "4k3/8/8/1n1pp3/3PPP2/2B5/1P6/2R1K3 b - - 0 1"
        before, after = _play(fen, "b5c3", "c1c3")

        notes = analyze_minor_pieces(build_context(before), build_context(after))

        assert len(notes) == 1
        assert notes[0].code == "unfavorable_minor_trade"
        assert notes[0].impact == ImbalanceImpact.NEGATIVE
        assert notes[0].details is not None
        assert notes[0].details["center"] == "closed"
        assert notes[0].details["my_piece"] == "knight"
        assert notes[0].details["opp_piece"] == "dark_bishop"


def test_analyze_strategy_groups_same_square_minor_trade() -> None:
    fen = "r3k3/8/8/b7/3P1P2/2B5/1P6/4K3 w - - 0 1"
    record = parse_pgn(f'[FEN "{fen}"]\n\n1. Bxa5 Rxa5 *\n')

    layers = analyze_strategy(record)

    assert len(layers) == 2
    assert any(n.code == "favorable_minor_trade" for n in layers[0].notes)
    assert layers[1].notes == ()
