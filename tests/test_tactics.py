import chess

from reassess.games import parse_pgn
from reassess.tactics.analyzer import analyze_tactics
from reassess.tactics.models import TacticalCategory, TacticalImpact
from reassess.tactics.motifs import analyze_motifs
from reassess.tactics.refutation import detect_refutation_notes


def _motifs(fen: str, uci: str) -> list[tuple[TacticalCategory, str, TacticalImpact]]:
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    assert move in board.legal_moves
    return [(n.category, n.code, n.impact) for n in analyze_motifs(board, move)]


class TestAnalyzeMotifs:
    def test_checkmate_and_mate_threat(self) -> None:
        # Scholar's mate: Qxf7#
        mate_fen = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
        assert (TacticalCategory.MOTIF, "checkmate", TacticalImpact.POSITIVE) in _motifs(
            mate_fen, "h5f7"
        )

        # Bc4 threatens Qxf7# (not check yet)
        threat_fen = "r1bqkbnr/pppp1ppp/2n5/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq - 2 3"
        assert (TacticalCategory.THREAT, "checkmate", TacticalImpact.POSITIVE) in _motifs(
            threat_fen, "f1c4"
        )

        # Giving check (not mate) does not emit a mate threat
        check_fen = "4k3/8/8/8/8/8/6R1/4K2R w - - 0 1"
        notes = _motifs(check_fen, "h1h8")
        assert (TacticalCategory.THREAT, "checkmate", TacticalImpact.POSITIVE) not in notes

    def test_fork_and_check_fork(self) -> None:
        # Knight forks undefended rook on a8 and defended rook on e8? Use king + rook for check_fork
        check_fork_fen = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
        notes = analyze_motifs(chess.Board(check_fork_fen), chess.Move.from_uci("d5c7"))
        fork_notes = [n for n in notes if n.code == "check_fork"]
        assert len(fork_notes) == 1
        assert fork_notes[0].details == {"targets": 2}

        # Knight forks undefended rook on a7 and defended queen on e7 (value 9 > 3)
        fork_fen = "5k2/r3q3/8/8/3N4/8/8/4K3 w - - 0 1"
        notes = analyze_motifs(chess.Board(fork_fen), chess.Move.from_uci("d4c6"))
        assert any(n.code == "fork" for n in notes)

    def test_fork_ignores_undefended_pawns_and_king_attacking_defended_pieces(self) -> None:
        # Knight attacks two undefended pawns -> not a fork
        pawns_fen = "4k3/8/2p1p3/8/3N4/8/8/4K3 w - - 0 1"
        assert not any("fork" in code for _, code, _ in _motifs(pawns_fen, "d4c6"))

        # King steps next to two mutually defended rooks -> king cannot capture defended pieces
        king_fen = "4k3/8/8/8/1r1r4/8/2K5/8 w - - 0 1"
        assert not any("fork" in code for _, code, _ in _motifs(king_fen, "c2c3"))

    def test_discovered_check_and_double_check(self) -> None:
        # White knight on e6 moves away, revealing rook on e1 checking black king on e8
        disc_fen = "4k3/8/4N3/8/8/8/8/4R1K1 w - - 0 1"
        assert (TacticalCategory.MOTIF, "discovered_check", TacticalImpact.POSITIVE) in _motifs(
            disc_fen, "e6d4"
        )

        # Knight moves to c7 giving check while rook on e1 also checks e8 -> double_check
        assert (TacticalCategory.MOTIF, "double_check", TacticalImpact.POSITIVE) in _motifs(
            disc_fen, "e6c7"
        )

    def test_pin_on_piece_but_not_pawn(self) -> None:
        # Bb5 pins knight on c6 to king on e8
        pin_fen = "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1"
        assert (TacticalCategory.MOTIF, "pin", TacticalImpact.POSITIVE) in _motifs(pin_fen, "f1b5")

        # Bb5 pins only a pawn on d7 -> ignored
        pawn_pin_fen = "4k3/3p4/8/8/8/8/8/4KB2 w - - 0 1"
        assert (TacticalCategory.MOTIF, "pin", TacticalImpact.POSITIVE) not in _motifs(
            pawn_pin_fen, "f1b5"
        )


class TestDetectRefutationNotes:
    def test_empty_or_illegal_pv_returns_empty(self) -> None:
        record = parse_pgn("1. e4 *\n")
        assert detect_refutation_notes(record.plies[0], ()) == ()
        assert detect_refutation_notes(record.plies[0], ("e1e8",)) == ()

    def test_blunder_emits_flipped_allows_notes(self) -> None:
        # White plays Kf1-e1?? allowing black knight fork Nc2+ (forks king on e1 + rook on a1)
        fen = "4k3/8/8/8/1n6/8/8/R4K2 w - - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Ke1 *\n')

        notes = detect_refutation_notes(record.plies[0], ("b4c2", "e1d2", "c2a1"))

        assert any(
            n.code == "allows_check_fork" and n.impact == TacticalImpact.NEGATIVE for n in notes
        )

    def test_recapture_evaluates_net_material_from_before_ply(self) -> None:
        # White plays Rxe5?? (rook for pawn), Black recaptures Nxe5 -> net -4 (opponent wins +4)
        fen = "4k3/8/2n5/4p3/8/8/8/4R1K1 w - - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Rxe5 *\n')

        notes = detect_refutation_notes(record.plies[0], ("c6e5",))

        mat = [n for n in notes if n.category == TacticalCategory.MATERIAL]
        assert len(mat) == 1
        assert mat[0].code == "allows_unequal_trade_won"
        assert mat[0].impact == TacticalImpact.NEGATIVE
        assert mat[0].details == {"delta": 4}

        # White plays Qxc2?? (queen for pawn), Black recaptures Rxc2 -> net -8 (opponent wins +8)
        q_fen = "4k3/8/8/8/8/8/r1p5/1Q2K3 w - - 0 1"
        q_record = parse_pgn(f'[FEN "{q_fen}"]\n\n1. Qxc2 *\n')
        q_notes = detect_refutation_notes(q_record.plies[0], ("a2c2",))
        q_mat = [n for n in q_notes if n.category == TacticalCategory.MATERIAL]
        assert len(q_mat) == 1
        assert q_mat[0].code == "allows_unequal_trade_won"
        assert q_mat[0].impact == TacticalImpact.NEGATIVE
        assert q_mat[0].details == {"delta": 8}

        # White plays Rxe5?? (rook for knight), Black recaptures dxe5 -> allows_exchange_won
        ex_fen = "4k3/8/3p4/4n3/8/8/8/4R1K1 w - - 0 1"
        ex_record = parse_pgn(f'[FEN "{ex_fen}"]\n\n1. Rxe5 *\n')
        ex_notes = detect_refutation_notes(ex_record.plies[0], ("d6e5",))
        ex_mat = [n for n in ex_notes if n.category == TacticalCategory.MATERIAL]
        assert len(ex_mat) == 1
        assert ex_mat[0].code == "allows_exchange_won"
        assert ex_mat[0].impact == TacticalImpact.NEGATIVE
        assert ex_mat[0].details == {"delta": 2}


class TestAnalyzeTacticsFixes:
    def test_recapture_ply_suppresses_duplicate_material_note(self) -> None:
        # 1. Nxe5 Nxe5 (equal knight trade, no best_pv passed):
        # ply 1 groups the same-square recapture -> net 0; ply 2 is a recapture -> no duplicate note
        fen = "4k3/8/2n5/4n3/8/5N2/8/4K3 w - - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Nxe5 Nxe5 *\n')

        layers = analyze_tactics(record)

        assert [n for n in layers[0].notes if n.category == TacticalCategory.MATERIAL] == []
        assert [n for n in layers[1].notes if n.category == TacticalCategory.MATERIAL] == []

    def test_bad_plies_controls_refutation_notes(self) -> None:
        # White hangs rook on e5 -> Black captures Nxe5
        fen = "4k3/8/2n5/8/8/8/8/4R1K1 w - - 0 1"
        record = parse_pgn(f'[FEN "{fen}"]\n\n1. Re5 *\n')

        without_bad = analyze_tactics(record, best_pv=(("c6e5",),), bad_plies=set())
        with_bad = analyze_tactics(record, best_pv=(("c6e5",),), bad_plies={1})

        assert without_bad[0].refutation_notes == ()
        assert any(
            n.code == "allows_material_gain" and n.impact == TacticalImpact.NEGATIVE
            for n in with_bad[0].refutation_notes
        )
