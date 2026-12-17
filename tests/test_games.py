import chess
import chess.pgn
import pytest

from reassess.games import (
    import_game_from_pgn_file,
    import_game_from_pgn_text,
    parse_pgn,
    to_record_game,
)


class TestImportGames:
    def test_missing_file(self, tmp_path):
        missing_pgn = tmp_path / "missing.pgn"

        with pytest.raises(FileNotFoundError):
            import_game_from_pgn_file(missing_pgn)

    def test_empty_pgn_file(self, tmp_path):
        empty_pgn = tmp_path / "empty.pgn"
        empty_pgn.write_text("", encoding="utf-8")

        with pytest.raises(ValueError, match="There is no games in file"):
            import_game_from_pgn_file(empty_pgn)

    def test_game_in_pgn_file(self, tmp_path):
        pgn_content = (
            '[Event "Casual Game"]\n'
            '[White "Player1"]\n'
            '[Black "Player2"]\n'
            '[Result "1-0"]\n\n'
            "1. e4 e5 2. Nf3 Nc6 1-0\n"
        )
        pgn_file = tmp_path / "game.pgn"
        pgn_file.write_text(pgn_content, encoding="utf-8")

        game = import_game_from_pgn_file(pgn_file)

        assert game.headers["White"] == "Player1"
        assert game.headers["Black"] == "Player2"
        assert game.headers["Result"] == "1-0"
        assert [move.uci() for move in game.mainline_moves()] == ["e2e4", "e7e5", "g1f3", "b8c6"]


class TestRecordGames:
    def test_black_starts_game(self):
        board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
        game = chess.pgn.Game()
        game.setup(board)
        game.add_variation(chess.Move.from_uci("e7e5"))

        record = to_record_game(game)

        assert len(record.plies) == 1
        assert record.plies[0].uci == "e7e5"
        assert record.plies[0].san == "e5"
        assert record.plies[0].piece == "p"

    def test_read_headers(self):
        game = chess.pgn.Game()
        game.headers["White"] = "Player1"
        game.headers["Black"] = "Player2"
        game.headers["Result"] = "1-0"
        game.headers["ECO"] = "A00"
        game.headers["WhiteElo"] = "1500"
        game.headers["BlackElo"] = "2000"

        record = to_record_game(game)

        assert record.headers.white == "Player1"
        assert record.headers.black == "Player2"
        assert record.headers.result == "1-0"
        assert record.headers.eco == "A00"
        assert record.headers.white_elo == 1500
        assert record.headers.black_elo == 2000

    def test_unusual_headers(self):
        game = chess.pgn.Game()
        game.headers["White"] = "?"
        game.headers["Black"] = "-"
        game.headers["WhiteElo"] = "?"
        game.headers["BlackElo"] = "-"

        record = to_record_game(game)

        assert record.headers.white is None
        assert record.headers.black is None
        assert record.headers.eco is None
        assert record.headers.white_elo is None
        assert record.headers.black_elo is None

    def test_parse_pgn_valid_plies_and_fens(self):
        pgn_text = (
            '[Event "Club Match"]\n'
            '[Date "2025.01.15"]\n'
            '[White "Alice"]\n'
            '[Black "Bob"]\n'
            '[TimeControl "600+5"]\n'
            '[Result "1-0"]\n\n'
            "1. e4 e5 2. Nf3 Nc6 1-0\n"
        )

        record = parse_pgn(pgn_text)

        assert record.headers.event == "Club Match"
        assert record.headers.date == "2025.01.15"
        assert record.headers.time_control == "600+5"
        assert len(record.plies) == 4

        first, second, third, fourth = record.plies
        assert first.number == 1
        assert first.piece == "P"
        assert first.is_white is True
        assert first.san == "e4"
        assert first.uci == "e2e4"
        assert first.fen_before == chess.STARTING_FEN
        assert second.fen_before == first.fen_after
        assert second.is_white is False
        assert second.piece == "p"
        assert third.fen_before == second.fen_after
        assert fourth.fen_before == third.fen_after
        assert fourth.san == "Nc6"

    @pytest.mark.parametrize("bad_elo", ["abc", "0", "-100", ""])
    def test_non_numeric_or_non_positive_elo_resolves_to_none(self, bad_elo: str):
        game = chess.pgn.Game()
        game.headers["WhiteElo"] = bad_elo
        game.headers["BlackElo"] = bad_elo

        record = to_record_game(game)

        assert record.headers.white_elo is None
        assert record.headers.black_elo is None

    def test_missing_elo_headers_resolve_to_none(self):
        record = parse_pgn("1. d4 d5 1/2-1/2\n")

        assert record.headers.white_elo is None
        assert record.headers.black_elo is None

    def test_pgn_with_comments_and_variations(self):
        pgn_text = (
            '[Event "Annotated"]\n\n'
            "1. e4 {Best by test} e5 (1... c5 2. Nf3) 2. Nf3 {Developing} Nc6 (2... Nf6) *\n"
        )

        record = parse_pgn(pgn_text)

        assert [ply.san for ply in record.plies] == ["e4", "e5", "Nf3", "Nc6"]
        assert [ply.number for ply in record.plies] == [1, 2, 3, 4]

    def test_empty_pgn_text_raises_value_error(self):
        with pytest.raises(ValueError, match="There is no games in file"):
            import_game_from_pgn_text("   \n  ")

    def test_malformed_pgn_text_raises_value_error(self):
        malformed_pgn = '[Event "Broken"]\n\n1. e4 e5 2. Qxd8 *\n'

        with pytest.raises(ValueError, match="There are errors in file"):
            parse_pgn(malformed_pgn)
