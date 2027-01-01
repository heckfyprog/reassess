from unittest.mock import patch

import chess
import chess.engine
from fastapi.testclient import TestClient

from reassess.engines.models import MaiaLayer, MoveClass, StockfishLayer
from reassess.engines.stockfish import MATE_SCORE
from reassess.games import import_game_from_pgn_text, to_record_game
from reassess.pipeline import GameAnalysis, PlyAnalysis
from reassess.strategy.models import (
    ImbalanceCategory,
    ImbalanceImpact,
    ImbalanceNote,
    StrategyLayer,
)
from reassess.tactics.models import (
    TacticalCategory,
    TacticalImpact,
    TacticalLayer,
    TacticalNote,
)
from reassess.web.app import app, create_app
from reassess.web.presenter import (
    format_clock,
    format_eval,
    uci_move_to_san,
    uci_pv_to_san,
)

client = TestClient(app)


def test_index_serves_html() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "reassess" in response.text


def test_static_assets_are_served() -> None:
    response = client.get("/static/js/main.js")
    assert response.status_code == 200


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_parse_endpoint_valid_and_invalid_pgn() -> None:
    resp = client.post("/api/parse", json={"pgn": '[White "A"]\n[Black "B"]\n\n1. e4 e5 *'})
    assert resp.status_code == 200
    data = resp.json()
    assert data["headers"]["white"] == "A"
    assert len(data["plies"]) == 2
    assert len(data["fens"]) == 3
    assert data["fens"][0] == chess.STARTING_FEN
    assert data["plies"][0]["san"] == "e4"
    assert data["plies"][1]["uci"] == "e7e5"

    assert client.post("/api/parse", json={"pgn": "   "}).status_code == 400
    assert client.post("/api/parse", json={"pgn": '[Event "Empty"]\n*'}).status_code == 400


def test_analyze_with_client_evals_and_length_mismatch() -> None:
    pgn = "1. e4 e5 *"
    bad_resp = client.post(
        "/api/analyze",
        json={"pgn": pgn, "client_evals": [{"eval_cp": 0}]},
    )
    assert bad_resp.status_code == 400
    assert "Expected 3 position evals" in bad_resp.json()["detail"]

    client_evals = [
        {"eval_cp": 20, "best_pv": ["e2e4"]},
        {"eval_cp": 15, "best_pv": ["e7e5"]},
        {"eval_cp": 10, "best_pv": ["g1f3"]},
    ]
    with patch("reassess.web.app.analyze_game") as mock_analyze:
        record = to_record_game(import_game_from_pgn_text(pgn))
        mock_analyze.return_value = GameAnalysis(
            mainline=record,
            ply_analyses=(),
            white_accuracy=0.0,
            black_accuracy=0.0,
        )
        ok_resp = client.post("/api/analyze", json={"pgn": pgn, "client_evals": client_evals})

    assert ok_resp.status_code == 200
    precomputed = mock_analyze.call_args.kwargs["precomputed_sf"]
    assert precomputed is not None
    assert len(precomputed) == 2
    assert precomputed[0].second_eval_before is None
    assert precomputed[0].pv_gap_win is None
    assert precomputed[0].is_sharp is False


def test_analyze_with_multipv_lines_returns_sharpness_and_refutations() -> None:
    pgn = "1. e4 e5 2. Qh5 Nc6 *"
    # Ply 1 (e4): sharp position before White's move (eval1=+300 vs eval2=0 => gap ~25% >= 12%)
    # Ply 3 (Qh5): drops from +30 to -200, after position has 4 MultiPV lines;
    #   3 of them punish the mistake (g7g6, d7d6, g8f6) and 1 does not (a7a6).
    client_evals = [
        {
            "eval_cp": 300,
            "best_pv": ["e2e4", "e7e5"],
            "lines": [
                {"eval_cp": 300, "pv": ["e2e4", "e7e5"]},
                {"eval_cp": 0, "pv": ["d2d4", "d7d5"]},
                {"eval_cp": -20, "pv": ["c2c4", "e7e5"]},
            ],
        },
        {
            "eval_cp": 25,
            "best_pv": ["e7e5", "g1f3"],
            "lines": [
                {"eval_cp": 25, "pv": ["e7e5", "g1f3"]},
                {"eval_cp": 35, "pv": ["c7c5", "g1f3"]},
                {"eval_cp": 40, "pv": ["e7e6", "d2d4"]},
            ],
        },
        {
            "eval_cp": 30,
            "best_pv": ["g1f3", "b8c6"],
            "lines": [
                {"eval_cp": 30, "pv": ["g1f3", "b8c6"]},
                {"eval_cp": 20, "pv": ["f1c4", "g8f6"]},
                {"eval_cp": 15, "pv": ["b1c3", "g8f6"]},
            ],
        },
        {
            "eval_cp": -200,
            "best_pv": ["g7g6", "h5f3"],
            "lines": [
                {"eval_cp": -200, "pv": ["g7g6", "h5f3"]},
                {"eval_cp": -180, "pv": ["d7d6", "f1c4"]},
                {"eval_cp": -160, "pv": ["g8f6", "h5e2"]},
                {"eval_cp": 10, "pv": ["a7a6", "f1c4"]},
            ],
        },
        {
            "eval_cp": 40,
            "best_pv": ["f1c4", "g7g6"],
            "lines": [
                {"eval_cp": 40, "pv": ["f1c4", "g7g6"]},
                {"eval_cp": 30, "pv": ["b1c3", "g8f6"]},
                {"eval_cp": 20, "pv": ["g1f3", "g8f6"]},
            ],
        },
    ]

    with patch("reassess.pipeline.analyze_maia", return_value=()) as mock_maia:
        resp = client.post(
            "/api/analyze",
            json={"pgn": pgn, "depth": 12, "client_evals": client_evals},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert len(data["plies"]) == 4

    ply1 = data["plies"][0]
    assert ply1["second_eval_before"] == 0
    assert ply1["pv_gap_win"] is not None
    assert ply1["pv_gap_win"] >= 12.0
    assert ply1["is_sharp"] is True

    ply3 = data["plies"][2]
    assert ply3["second_eval_before"] == 20
    assert ply3["is_sharp"] is False
    assert ply3["best_move"] == "Nf3"
    assert ply3["best_move_uci"] == "g1f3"

    refuting_by_ply = mock_maia.call_args.kwargs["refuting_by_ply"]
    assert refuting_by_ply[3] == ("g7g6", "d7d6", "g8f6")


def test_analyze_invalid_pgn_returns_400() -> None:
    response = client.post("/api/analyze", json={"pgn": "   ", "depth": 10})
    assert response.status_code == 400


def test_analyze_pgn_without_moves_returns_400() -> None:
    response = client.post("/api/analyze", json={"pgn": '[Event "Empty"]\n*', "depth": 10})
    assert response.status_code == 400


def test_analyze_validation_errors_return_422() -> None:
    assert client.post("/api/analyze", json={"pgn": "", "depth": 12}).status_code == 422
    assert client.post("/api/analyze", json={"pgn": "1. e4", "depth": 0}).status_code == 422
    assert client.post("/api/analyze", json={"pgn": "1. e4", "depth": 25}).status_code == 422


def test_analyze_engine_error_returns_503() -> None:
    pgn = "1. e4 e5"
    with patch(
        "reassess.web.app.analyze_game",
        side_effect=chess.engine.EngineTerminatedError("engine crashed"),
    ):
        response = client.post("/api/analyze", json={"pgn": pgn, "depth": 10})

    assert response.status_code == 503
    assert "Stockfish engine error" in response.json()["detail"]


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
                tactics=TacticalLayer(1),
                strategy=StrategyLayer(1),
                practical_loss=0.0,
                classification=MoveClass.GOOD,
            ),
            PlyAnalysis(
                ply_number=2,
                engine=StockfishLayer(2, 25, 30, 0, 0.0),
                human=None,
                tactics=TacticalLayer(2),
                strategy=StrategyLayer(2),
                practical_loss=0.0,
                classification=MoveClass.GOOD,
            ),
            PlyAnalysis(
                ply_number=3,
                engine=StockfishLayer(
                    3, 30, -50, 80, 7.5, ("g7g6",), ("g7g6", "h5f3"), best_move="g1f3"
                ),
                human=MaiaLayer(3, 1500, 0.65),
                tactics=TacticalLayer(
                    3,
                    refutation_notes=(
                        TacticalNote(
                            category=TacticalCategory.MATERIAL,
                            code="allows_material_gain",
                            impact=TacticalImpact.NEGATIVE,
                        ),
                    ),
                ),
                strategy=StrategyLayer(
                    3,
                    notes=(
                        ImbalanceNote(
                            category=ImbalanceCategory.DEVELOPMENT,
                            code="early_queen_sortie",
                            impact=ImbalanceImpact.NEGATIVE,
                            details={"piece": "Q"},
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
                tactics=TacticalLayer(4),
                strategy=StrategyLayer(4),
                practical_loss=25.0,
                classification=MoveClass.BLUNDER,
            ),
        ),
        white_accuracy=88.5,
        black_accuracy=72.0,
    )

    with patch("reassess.web.app.analyze_game", return_value=fake_analysis) as mock_analyze:
        response = client.post("/api/analyze", json={"pgn": pgn, "depth": 8})

    mock_analyze.assert_called_once()
    assert mock_analyze.call_args.kwargs == {"depth": 8, "precomputed_sf": None}
    assert response.status_code == 200

    data = response.json()
    assert data["initial_fen"] == chess.STARTING_FEN
    assert data["headers"]["white"] == "Alice"
    assert data["headers"]["black"] == "Bob"
    assert data["headers"]["result"] == "*"
    assert data["white_accuracy"] == 88.5
    assert data["black_accuracy"] == 72.0
    assert len(data["plies"]) == 4

    ply1 = data["plies"][0]
    assert ply1["clock_text"] == "3:32"
    assert ply1["eval_text"] == "+0.2"
    assert ply1["classification"] == "good"
    assert ply1["best_move_uci"] is None
    assert data["plies"][1]["clock_text"] is None

    ply3 = data["plies"][2]
    assert ply3["move_number"] == 2
    assert ply3["is_white"] is True
    assert ply3["san"] == "Qh5"
    assert ply3["classification"] == "inaccuracy"
    assert ply3["best_move"] == "Nf3"
    assert ply3["best_move_uci"] == "g1f3"
    assert ply3["best_pv"] == ["g6", "Qf3"]
    assert ply3["best_pv_uci"] == ["g7g6", "h5f3"]
    assert ply3["eval_after"] == -50
    assert ply3["eval_text"] == "-0.5"
    assert ply3["refutation_prob"] == 0.65
    assert ply3["notes"] == [
        {
            "category": "development",
            "code": "early_queen_sortie",
            "impact": "negative",
            "details": {"piece": "Q"},
        }
    ]
    assert ply3["refutation_notes"] == [
        {
            "category": "material",
            "code": "allows_material_gain",
            "impact": "negative",
            "details": {},
        }
    ]
    assert ply3["comment"] == "Ранняя вылазка ферзём теряет темп."


def test_presenter_formatting_helpers() -> None:
    assert format_clock(None) is None
    assert format_clock(-5) is None
    assert format_clock(212) == "3:32"
    assert format_clock(3665) == "1:01:05"

    assert format_eval(None) == "0.0"
    assert format_eval(3) == "0.0"
    assert format_eval(145) == "+1.4"
    assert format_eval(-230) == "-2.3"
    assert format_eval(MATE_SCORE - 3) == "#3"
    assert format_eval(-(MATE_SCORE - 2)) == "-#2"

    assert uci_move_to_san(chess.STARTING_FEN, "g1f3") == "Nf3"
    assert uci_move_to_san(chess.STARTING_FEN, "invalid") is None
    assert uci_move_to_san(chess.STARTING_FEN, "e1e2") is None

    assert uci_pv_to_san(chess.STARTING_FEN, ("e2e4", "e7e5", "g1f3")) == ["e4", "e5", "Nf3"]
    assert uci_pv_to_san(chess.STARTING_FEN, ("e2e4", "bad", "g1f3")) == ["e4"]


def test_dev_routes_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("REASSESS_DEV", raising=False)
    dev_off_client = TestClient(create_app())
    assert dev_off_client.get("/dev").status_code == 404
    assert dev_off_client.get("/dev-assets/dev-panel.js").status_code == 404

    monkeypatch.setenv("REASSESS_DEV", "0")
    dev_zero_client = TestClient(create_app())
    assert dev_zero_client.get("/dev").status_code == 404
    assert dev_zero_client.get("/dev-assets/dev-panel.js").status_code == 404


def test_dev_routes_enabled_via_env(monkeypatch) -> None:
    monkeypatch.setenv("REASSESS_DEV", "1")
    dev_on_client = TestClient(create_app())
    resp = dev_on_client.get("/dev")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "dev-panel" in resp.text

    asset_resp = dev_on_client.get("/dev-assets/dev-panel.js")
    assert asset_resp.status_code == 200
