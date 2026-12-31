import chess

from reassess.strategy.context import build_context
from reassess.strategy.imbalances.pawns import (
    analyze_pawn_structures,
    classify_backward_pawns,
    classify_doubled_pawns,
    classify_isolated_pawns,
    classify_passed_pawns,
)
from reassess.strategy.imbalances.pawns.backward import is_backward
from reassess.strategy.imbalances.pawns.islands import count_islands
from reassess.strategy.imbalances.pawns.isolated import is_isolated
from reassess.strategy.imbalances.pawns.passed import is_passed
from reassess.strategy.models import ImbalanceCategory, ImbalanceImpact


def _play(fen: str, uci: str) -> tuple[chess.Board, chess.Board]:
    before = chess.Board(fen)
    after = before.copy()
    move = chess.Move.from_uci(uci)
    assert move in after.legal_moves
    after.push(move)
    return before, after


class TestPawnClassifiers:
    def test_count_islands(self) -> None:
        assert count_islands(build_context(chess.Board()), chess.WHITE) == 1
        # Pawns on a2, b2 | d4 | f2, g2 -> 3 islands
        fen = "4k3/8/8/8/3P4/8/PP3PP1/4K3 w - - 0 1"
        assert count_islands(build_context(chess.Board(fen)), chess.WHITE) == 3
        assert count_islands(build_context(chess.Board(fen)), chess.BLACK) == 0

    def test_isolated_pawn_detection_and_classification(self) -> None:
        # Dynamic central IQP on d5 (rel_rank 4, unblocked, >= 2 minors)
        dyn_fen = "4k3/8/8/3P4/8/8/8/2B1KN2 w - - 0 1"
        dyn_ctx = build_context(chess.Board(dyn_fen))
        assert is_isolated(dyn_ctx, chess.D5, chess.WHITE)
        assert classify_isolated_pawns(dyn_ctx, chess.WHITE) == {chess.D5: "dynamic"}

        # Flank isolated pawn on a4 -> weak even with minors
        flank_fen = "4k3/8/8/8/P7/8/8/2B1KN2 w - - 0 1"
        assert classify_isolated_pawns(build_context(chess.Board(flank_fen)), chess.WHITE) == {
            chess.A4: "weak"
        }

        # Central isolated pawn in low-minor endgame -> weak
        endgame_fen = "4k3/8/8/3P4/8/8/8/4K3 w - - 0 1"
        assert classify_isolated_pawns(build_context(chess.Board(endgame_fen)), chess.WHITE) == {
            chess.D5: "weak"
        }

    def test_backward_pawn_detection_and_classification(self) -> None:
        # White pawn on c3 with b4 pawn ahead; Black pawn on d5 controls c4 -> c3 is backward
        bw_fen = "4k3/8/8/3p4/1P6/2P5/8/4K3 w - - 0 1"
        bw_ctx = build_context(chess.Board(bw_fen))
        assert is_backward(bw_ctx, chess.C3, chess.WHITE)
        assert classify_backward_pawns(bw_ctx, chess.WHITE) == {chess.C3: "weak"}

        # Isolated pawn is not classified as backward
        iso_fen = "4k3/8/8/3p4/8/2P5/8/4K3 w - - 0 1"
        assert not is_backward(build_context(chess.Board(iso_fen)), chess.C3, chess.WHITE)

        # Pawn on starting rank (c2) with d5 controlling c4 (double_sq), c3 unattacked -> temporary
        temp_fen = "4k3/8/8/3p4/1P6/8/2P5/4K3 w - - 0 1"
        temp_ctx = build_context(chess.Board(temp_fen))
        assert is_backward(temp_ctx, chess.C2, chess.WHITE)
        assert classify_backward_pawns(temp_ctx, chess.WHITE) == {chess.C2: "temporary"}

    def test_passed_pawn_detection_and_classification(self) -> None:
        # Doubled pawns on e4/e5 with no black pawns on d/e/f: only front pawn (e5) is passed
        fen = "4k3/8/8/4P3/4P3/8/8/4K3 w - - 0 1"
        c = build_context(chess.Board(fen))
        assert is_passed(c, chess.E5, chess.WHITE)
        assert not is_passed(c, chess.E4, chess.WHITE)
        assert classify_passed_pawns(c, chess.WHITE) == {chess.E5: "strong"}

        # Blockaded by enemy knight on e6 -> blockaded
        blocked_fen = "4k3/8/4n3/4P3/8/8/8/4K3 w - - 0 1"
        assert classify_passed_pawns(build_context(chess.Board(blocked_fen)), chess.WHITE) == {
            chess.E5: "blockaded"
        }

        # Enemy pawn on f6 can control e5's path -> not passed
        not_passed_fen = "4k3/8/5p2/4P3/8/8/8/4K3 w - - 0 1"
        assert not is_passed(build_context(chess.Board(not_passed_fen)), chess.E5, chess.WHITE)

    def test_doubled_pawn_classification(self) -> None:
        # Central doubled pawns on d3/d4 with e2 pawn (not isolated, open c-file) -> beneficial
        ben_fen = "4k3/8/8/8/3P4/3P4/4P3/4K3 w - - 0 1"
        assert classify_doubled_pawns(build_context(chess.Board(ben_fen)), chess.WHITE) == {
            "d": "beneficial"
        }

        # Fixed, undefended doubled pawns on c3/c4 attacked by black rook on g4 -> weak
        weak_fen = "4k3/8/8/2p5/2P3r1/2P5/8/4K3 w - - 0 1"
        assert classify_doubled_pawns(build_context(chess.Board(weak_fen)), chess.WHITE) == {
            "c": "weak"
        }


class TestPawnStructureTransitions:
    def test_undoubling_and_creating_passed_pawn(self) -> None:
        # White doubled pawns on d3/d4; 1. dxc5 undoubles d-file and creates passed pawn on c5
        fen = "4k3/8/8/2p5/3P4/3P4/8/4K3 w - - 0 1"
        before, after = _play(fen, "d4c5")

        notes = analyze_pawn_structures(build_context(before), build_context(after))
        codes = {n.code: n.impact for n in notes}

        assert all(n.category == ImbalanceCategory.PAWN_STRUCTURE for n in notes)
        assert codes["doubled_pawns_undoubled"] == ImbalanceImpact.POSITIVE
        assert codes["created_passed_pawn"] == ImbalanceImpact.POSITIVE

    def test_compensated_island_split_suppresses_damaged_own_structure(self) -> None:
        # White pawns on a2, b2, c2, d2; 1. cxd3 captures knight on d3 ->
        # islands 1 -> 2, but doubled d-pawns are "beneficial", so no damaged_own_structure
        fen = "4k3/8/8/8/8/3n4/PPPP4/4K3 w - - 0 1"
        before, after = _play(fen, "c2d3")

        notes = analyze_pawn_structures(build_context(before), build_context(after))
        codes = {n.code for n in notes}

        assert "doubled_own_pawns" in codes
        assert "damaged_own_structure" not in codes

    def test_uncompensated_island_split_emits_damaged_own_structure(self) -> None:
        # 1. bxa3 creates fixed, weak doubled a-pawns (attacked by Rh3) and splits islands 1 -> 2
        fen = "4k3/8/8/8/p7/n6r/PPPP4/4K3 w - - 0 1"
        before, after = _play(fen, "b2a3")

        notes = analyze_pawn_structures(build_context(before), build_context(after))
        codes = {n.code: n.impact for n in notes}

        assert codes["damaged_own_structure"] == ImbalanceImpact.NEGATIVE
