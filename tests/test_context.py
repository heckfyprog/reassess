import dataclasses

import chess
import pytest

from reassess.strategy.context import (
    build_context,
    file_wing,
    is_light_square,
    relative_rank,
    square_color,
)

KINGS = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"


def ctx(fen: str):
    return build_context(chess.Board(fen))


class TestHelpers:
    def test_square_color(self) -> None:
        assert square_color(chess.A1) == "dark"
        assert square_color(chess.H1) == "light"
        assert square_color(chess.A8) == "light"
        assert is_light_square(chess.D5)
        assert not is_light_square(chess.D4)

    def test_relative_rank(self) -> None:
        assert relative_rank(chess.E2, chess.WHITE) == 1
        assert relative_rank(chess.E2, chess.BLACK) == 6
        assert relative_rank(chess.E7, chess.BLACK) == 1

    @pytest.mark.parametrize(
        ("file_idx", "wing"),
        [(0, "queenside"), (2, "queenside"), (3, "center"), (4, "center"),
         (5, "kingside"), (7, "kingside")],
    )  # fmt: skip
    def test_file_wing(self, file_idx: int, wing: str) -> None:
        assert file_wing(file_idx) == wing


class TestPawnStructure:
    def test_start_position_has_no_open_files(self) -> None:
        c = ctx(chess.STARTING_FEN)
        assert c.open_files == frozenset()
        assert c.white.half_open_files == frozenset()
        assert c.black.half_open_files == frozenset()
        for f in range(8):
            assert c.white.pawn_count_on_file(f) == 1
            assert c.black.pawn_count_on_file(f) == 1

    def test_open_and_half_open_files(self) -> None:
        # a-file: only white pawn; b-file: only black pawn; c-file: none; rest: both
        fen = "4k3/1p1ppppp/8/8/8/8/P2PPPPP/4K3 w - - 0 1"
        c = ctx(fen)
        assert c.open_files == frozenset({2})
        # white has no pawn on b but black does -> half-open for white
        assert c.white.half_open_files == frozenset({1})
        assert c.black.half_open_files == frozenset({0})

    def test_pawns_by_file_sorted_rear_first(self) -> None:
        # doubled pawns on e-file for both sides
        c = ctx("4k3/8/4p3/4p3/4P3/4P3/8/4K3 w - - 0 1")
        assert c.white.pawns_on_file(4) == (chess.E3, chess.E4)
        assert c.black.pawns_on_file(4) == (chess.E6, chess.E5)

    def test_out_of_range_file(self) -> None:
        c = ctx(chess.STARTING_FEN)
        assert c.white.pawns_on_file(-1) == ()
        assert c.white.pawns_on_file(8) == ()
        assert c.white.pawn_count_on_file(8) == 0


class TestAttacks:
    def test_pawn_attacks_only_include_pawns(self) -> None:
        c = ctx("4k3/8/8/8/3P4/8/8/3NK3 w - - 0 1")
        assert set(c.white.pawn_attacks) == {chess.C5, chess.E5}
        assert chess.C3 in c.white.all_attacks  # knight d1
        assert chess.C3 not in c.white.pawn_attacks

    def test_attack_counts(self) -> None:
        # d4 attacked by white pawn e3 and white knight f3 -> 2
        c = ctx("4k3/8/8/8/8/4PN2/8/4K3 w - - 0 1")
        assert c.white.attack_count(chess.D4) == 2
        assert c.black.attack_count(chess.D4) == 0

    def test_control_balance_is_antisymmetric(self) -> None:
        c = ctx("4k3/8/8/3p4/8/4PN2/8/4K3 w - - 0 1")
        # d4: white pawn e3 + knight f3 (2), black pawn d5 doesn't attack d4 -> 0
        assert c.control_balance(chess.D4, chess.WHITE) == 2
        assert c.control_balance(chess.D4, chess.BLACK) == -2
        # e4: black pawn d5 attacks it, white nothing -> -1 for white
        assert c.control_balance(chess.E4, chess.WHITE) == -1
        for sq in chess.SQUARES:
            assert c.control_balance(sq, chess.WHITE) == -c.control_balance(sq, chess.BLACK)

    def test_pawn_future_attacks(self) -> None:
        c = ctx("4k3/8/8/8/3P4/8/8/4K3 w - - 0 1")
        fut = c.white.pawn_future_attacks
        # c and e files, ranks above the pawn
        assert {chess.C5, chess.C8, chess.E5, chess.E8} <= set(fut)
        assert chess.C4 not in fut and chess.C3 not in fut
        assert chess.D5 not in fut  # own file is not covered
        assert c.white.can_pawn_control(chess.E6)

    def test_pawn_future_attacks_black_goes_down(self) -> None:
        c = ctx("4k3/8/8/3p4/8/8/8/4K3 w - - 0 1")
        fut = c.black.pawn_future_attacks
        assert {chess.C4, chess.C1, chess.E4, chess.E1} <= set(fut)
        assert chess.C5 not in fut and chess.C6 not in fut


class TestKing:
    def test_king_square_and_wing(self) -> None:
        c = ctx("6k1/8/8/8/8/8/8/2K5 w - - 0 1")
        assert c.white.king_square == chess.C1
        assert c.white.king_wing == "queenside"
        assert c.black.king_square == chess.G8
        assert c.black.king_wing == "kingside"
        assert ctx(KINGS).white.king_wing == "center"

    def test_king_zone_white_extends_up(self) -> None:
        zone = set(ctx("6k1/8/8/8/8/8/8/6K1 w - - 0 1").white.king_zone)
        expected = {chess.square(f, r) for f in (5, 6, 7) for r in (0, 1, 2)}
        assert zone == expected

    def test_king_zone_black_extends_down(self) -> None:
        zone = set(ctx("6k1/8/8/8/8/8/8/6K1 w - - 0 1").black.king_zone)
        expected = {chess.square(f, r) for f in (5, 6, 7) for r in (5, 6, 7)}
        assert zone == expected

    def test_missing_king_does_not_crash(self) -> None:
        board = chess.Board("8/8/8/8/8/8/8/4K3 w - - 0 1")  # no black king
        c = build_context(board)
        assert c.black.king_square is None
        assert c.black.king_wing == "center"
        assert len(c.black.king_zone) == 0


class TestMaterialAndPhase:
    def test_non_pawn_material(self) -> None:
        c = ctx(chess.STARTING_FEN)
        assert c.white.non_pawn_material == 31
        assert c.black.non_pawn_material == 31
        # pawns and kings don't count: R + B = 8
        assert ctx("4k3/pppp4/8/8/8/8/8/R3KB2 w - - 0 1").white.non_pawn_material == 8

    def test_opening(self) -> None:
        assert ctx(chess.STARTING_FEN).phase == "opening"

    def test_middlegame(self) -> None:
        fen = "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 w - - 0 20"
        assert ctx(fen).phase == "middlegame"

    def test_late_opening_with_undeveloped_minors(self) -> None:
        fen = chess.STARTING_FEN.replace("0 1", "0 11")
        assert ctx(fen).phase == "opening"

    def test_endgame_low_material(self) -> None:
        assert ctx("4k3/pp4pp/8/8/8/8/PP4PP/R3K2R w - - 0 30").phase == "endgame"

    def test_endgame_queens_with_little_else(self) -> None:
        # each side Q + N = 12 <= 13, total 24 > 20
        assert ctx("3qk1n1/8/8/8/8/8/8/1N1QK3 w - - 0 30").phase == "endgame"

    def test_early_move_number_overridden_by_low_material(self) -> None:
        assert ctx(KINGS).phase == "endgame"


class TestCenter:
    def test_start_is_semi_open(self) -> None:
        assert ctx(chess.STARTING_FEN).center == "semi_open"

    def test_closed_center(self) -> None:
        assert ctx("4k3/8/8/3pp3/3PP3/8/8/4K3 w - - 0 1").center == "closed"

    def test_open_center(self) -> None:
        assert ctx("4k3/pp3ppp/8/8/8/8/PP3PPP/4K3 w - - 0 1").center == "open"

    def test_one_locked_pair_is_semi_open(self) -> None:
        assert ctx("4k3/8/8/3p4/3P4/8/8/4K3 w - - 0 1").center == "semi_open"


class TestOutpostAndSafety:
    # white pawn d4 supports knight e5; black has no pawns that can attack e5
    OUTPOST = "4k3/8/8/4N3/3P4/8/8/4K3 w - - 0 1"

    def test_outpost_square(self) -> None:
        c = ctx(self.OUTPOST)
        assert c.is_outpost_square(chess.E5, chess.WHITE)

    def test_not_outpost_if_enemy_pawn_can_challenge(self) -> None:
        # black pawn on d7 can still go to d6 and attack e5
        c = ctx("4k3/3p4/8/4N3/3P4/8/8/4K3 w - - 0 1")
        assert not c.is_outpost_square(chess.E5, chess.WHITE)

    def test_not_outpost_without_pawn_support(self) -> None:
        c = ctx("4k3/8/8/4N3/8/8/8/4K3 w - - 0 1")
        assert not c.is_outpost_square(chess.E5, chess.WHITE)

    def test_piece_supported_outpost_allowed_on_inner_files_only(self) -> None:
        # Rook on e1 safely supports e5 (inner file, no enemy pawns can challenge) -> outpost
        inner = ctx("4k3/8/8/4N3/8/8/8/4R1K1 w - - 0 1")
        assert inner.is_outpost_square(chess.E5, chess.WHITE)

        # Edge file a5 supported only by rook on a1 -> not an outpost
        edge = ctx("4k3/8/8/N7/8/8/8/R3K3 w - - 0 1")
        assert not edge.is_outpost_square(chess.A5, chess.WHITE)

    def test_not_outpost_on_own_back_ranks(self) -> None:
        # c3 supported by pawn b2, but relative rank 2 is too low
        c = ctx("4k3/8/8/8/8/2N5/1P6/4K3 w - - 0 1")
        assert not c.is_outpost_square(chess.C3, chess.WHITE)

    def test_outpost_for_black_mirrors_white(self) -> None:
        c = ctx("4k3/8/8/3p4/4n3/8/8/4K3 w - - 0 1")  # black pawn d5 supports e4
        assert c.is_outpost_square(chess.E4, chess.BLACK)
        assert not c.is_outpost_square(chess.E4, chess.WHITE)

    def test_unsafe_when_attacked_by_pawn(self) -> None:
        c = ctx("4k3/8/3p4/8/4N3/8/8/4K3 w - - 0 1")
        assert not c.is_safe_for_piece(chess.E5, chess.WHITE)

    def test_safe_when_unattacked(self) -> None:
        assert ctx(self.OUTPOST).is_safe_for_piece(chess.E5, chess.WHITE)

    def test_attacked_but_defended_is_safe(self) -> None:
        # black rook e8 attacks e4; white defends e4 with pawn d3 and... balance 0
        c = ctx("4r1k1/8/8/8/8/3P4/8/4K3 w - - 0 1")
        assert c.control_balance(chess.E4, chess.WHITE) == 0
        assert c.is_safe_for_piece(chess.E4, chess.WHITE)

    def test_attacked_and_underdefended_is_unsafe(self) -> None:
        c = ctx("4r1k1/8/8/8/8/8/8/4K3 w - - 0 1")
        assert not c.is_safe_for_piece(chess.E4, chess.WHITE)


class TestContextObject:
    def test_side_and_opponent(self) -> None:
        c = ctx(chess.STARTING_FEN)
        assert c.side(chess.WHITE) is c.white
        assert c.side(chess.BLACK) is c.black
        assert c.opponent(chess.WHITE) is c.black
        assert c.opponent(chess.BLACK) is c.white
        assert c.white.color == chess.WHITE and c.black.color == chess.BLACK

    def test_context_is_frozen(self) -> None:
        c = ctx(chess.STARTING_FEN)
        with pytest.raises(dataclasses.FrozenInstanceError):
            c.phase = "endgame"  # type: ignore[misc]

    def test_attack_counts_cover_all_squares(self) -> None:
        c = ctx(chess.STARTING_FEN)
        assert len(c.white.attack_counts) == 64
        # start position: white attacks all of rank 3 and nothing on rank 5+
        assert all(c.white.attack_count(chess.square(f, 2)) >= 1 for f in range(8))
        assert all(c.white.attack_count(chess.square(f, 4)) == 0 for f in range(8))
