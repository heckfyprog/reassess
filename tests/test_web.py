from unittest.mock import patch

from fastapi.testclient import TestClient

from reassess.games import import_game_from_pgn_text, to_record_game
from reassess.models import (
    GameAnalysis,
    ImbalanceCategory,
    ImbalanceImpact,
    ImbalanceLayer,
    ImbalanceNote,
    MaiaLayer,
    MoveClass,
    PlyAnalysis,
    StockfishLayer,
)
from web.app import app

client = TestClient(app)


def test_index_serves_html() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "reassess" in response.text


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_invalid_pgn_returns_400() -> None:
    response = client.post("/api/analyze", json={"pgn": "   ", "depth": 10})
    assert response.status_code == 400


def test_analyze_pgn_without_moves_returns_400() -> None:
    response = client.post("/api/analyze", json={"pgn": '[Event "Empty"]\n*', "depth": 10})
    assert response.status_code == 400


def test_analyze_valid_pgn_serializes_analysis() -> None:
    pgn = '[White "Alice"]\n[Black "Bob"]\n\n1. e4 { [%clk 0:03:32] } 1... e5 2. Qh5 Nc6'
    record = to_record_game(import_game_from_pgn_text(pgn))

    fake_analysis = GameAnalysis(
        mainline=record,
        ply_analyses=(
            PlyAnalysis(
                ply_number=1,
                engine=StockfishLayer(1, 20, 25, 0, 0.0),
                human=None,
                imbalances=ImbalanceLayer(1),
                practical_loss=0.0,
                classification=MoveClass.GREAT,
            ),
            PlyAnalysis(
                ply_number=2,
                engine=StockfishLayer(2, 25, 30, 0, 0.0),
                human=None,
                imbalances=ImbalanceLayer(2),
                practical_loss=0.0,
                classification=MoveClass.GOOD,
            ),
            PlyAnalysis(
                ply_number=3,
                engine=StockfishLayer(
                    3, 30, -50, 80, 7.5, ("g7g6",), ("g7g6", "h5f3"), best_move="g1f3"
                ),
                human=MaiaLayer(3, 1500, 0.65),
                imbalances=ImbalanceLayer(
                    3,
                    notes=(),
                    refutation_notes=(
                        ImbalanceNote(
                            category=ImbalanceCategory.MATERIAL,
                            code="allows_material_gain",
                            impact=ImbalanceImpact.NEGATIVE,
                        ),
                    ),
                ),
                practical_loss=5.9,
                classification=MoveClass.INACCURACY,
                comment="Ранняя вылазка ферзём теряет темп.",
            ),
            PlyAnalysis(
                ply_number=4,
                engine=StockfishLayer(4, -50, 200, 250, 25.0),
                human=None,
                imbalances=ImbalanceLayer(4),
                practical_loss=25.0,
                classification=MoveClass.BLUNDER,
            ),
        ),
        white_accuracy=88.5,
        black_accuracy=72.0,
    )

    with patch("web.app.analyze_game", return_value=fake_analysis) as mock_analyze:
        response = client.post("/api/analyze", json={"pgn": pgn, "depth": 8})

    mock_analyze.assert_called_once()
    assert response.status_code == 200
    data = response.json()
    assert data["headers"]["white"] == "Alice"
    assert data["headers"]["black"] == "Bob"
    assert data["white_accuracy"] == 88.5
    assert data["black_accuracy"] == 72.0
    assert len(data["plies"]) == 4
    assert data["plies"][0]["clock_text"] == "3:32"
    assert data["plies"][1]["clock_text"] is None

    ply3 = data["plies"][2]
    assert ply3["san"] == "Qh5"
    assert ply3["classification"] == "inaccuracy"
    assert ply3["best_move"] == "Nf3"
    assert ply3["best_pv"] == ["g6", "Qf3"]
    assert ply3["best_pv_uci"] == ["g7g6", "h5f3"]
    assert ply3["summary_lines"][0] == "Inaccuracy. Nf3 was best."
    assert not any("материала" in line for line in ply3["summary_lines"])
    assert any("Ранняя вылазка ферзём" in line for line in ply3["summary_lines"])
