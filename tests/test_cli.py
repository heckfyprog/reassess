import json
from pathlib import Path

import pytest

from reassess import cli
from reassess.cli import main
from reassess.engines.models import MoveClass
from reassess.games import GameRecord
from reassess.pipeline import GameAnalysis, PlyAnalysis


def _write_sample_pgn(tmp_path: Path) -> Path:
    pgn = tmp_path / "sample.pgn"
    pgn.write_text('[White "Alice"]\n[Black "Bob"]\n\n1. e4 e5 *\n', encoding="utf-8")
    return pgn


def _fake_analysis(record: GameRecord, _depth: int = 12) -> GameAnalysis:
    return GameAnalysis(
        mainline=record,
        ply_analyses=(
            PlyAnalysis(
                ply_number=1,
                engine=None,
                human=None,
                tactics=None,
                strategy=None,
                practical_loss=0.0,
                classification=MoveClass.GREAT,
            ),
        ),
        white_accuracy=95.0,
        black_accuracy=90.0,
    )


def test_missing_file_returns_error(tmp_path: Path) -> None:
    assert main([str(tmp_path / "no.pgn")]) == 1


def test_text_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pgn = _write_sample_pgn(tmp_path)
    monkeypatch.setattr(cli, "analyze_game", _fake_analysis)

    code = main([str(pgn)])
    captured = capsys.readouterr()

    assert code == 0
    assert "GameAnalysis(" in captured.out
    assert "white_accuracy=95.0" in captured.out


def test_json_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pgn = _write_sample_pgn(tmp_path)
    monkeypatch.setattr(cli, "analyze_game", _fake_analysis)

    code = main([str(pgn), "-f", "json"])
    captured = capsys.readouterr()

    assert code == 0
    payload = json.loads(captured.out)
    assert payload["schema_version"] == "1.0"
    assert payload["white_accuracy"] == 95.0
    assert payload["black_accuracy"] == 90.0
    assert payload["headers"]["white"] == "Alice"
    assert len(payload["plies"]) == 1
    assert payload["plies"][0]["classification"] == "great"


def test_unsupported_format_exits_nonzero(tmp_path: Path) -> None:
    pgn = _write_sample_pgn(tmp_path)

    with pytest.raises(SystemExit) as exc_info:
        main([str(pgn), "-f", "xml"])

    assert exc_info.value.code != 0
