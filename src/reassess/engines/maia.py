from collections import deque
from collections.abc import Collection
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import chess

from reassess.engines.models import DEFAULT_ELO, MaiaLayer
from reassess.games import GameRecord

MODEL_NAME = "maia3-5m"


@dataclass(frozen=True, slots=True)
class _MaiaRuntime:
    cfg: Any
    model: Any
    all_moves_dict: dict[str, int]
    idx_to_move: dict[int, str]


@lru_cache(maxsize=1)
def _get_runtime() -> _MaiaRuntime:
    from maia3.model_registry import (  # pyright: ignore[reportMissingImports]
        resolve_checkpoint_path,
    )
    from maia3.uci import (  # pyright: ignore[reportMissingImports]
        load_model,
        parse_args,
    )
    from maia3.utils import (  # pyright: ignore[reportMissingImports]
        get_all_possible_moves,
    )

    cfg = parse_args(["--model", MODEL_NAME, "--use-uci-history"])
    cfg.checkpoint_path = resolve_checkpoint_path(
        cfg.model_spec,
        checkpoint_filename=cfg.checkpoint_filename,
        cache_dir=cfg.cache_dir,
        revision=cfg.revision,
        local_files_only=cfg.local_files_only,
        force_download=cfg.force_download,
        token=cfg.hf_token,
    )
    model = load_model(cfg)
    all_moves = get_all_possible_moves()
    all_moves_dict = {move: idx for idx, move in enumerate(all_moves)}
    idx_to_move = {idx: move for move, idx in all_moves_dict.items()}

    return _MaiaRuntime(
        cfg=cfg,
        model=model,
        all_moves_dict=all_moves_dict,
        idx_to_move=idx_to_move,
    )


def predict_move_probs(fens_history: list[str], self_elo: int, opp_elo: int) -> dict[str, float]:
    if not fens_history:
        return {}

    board = chess.Board(fens_history[-1])
    if board.is_game_over():
        return {}

    import torch  # pyright: ignore[reportMissingImports]
    from maia3.dataset import (  # pyright: ignore[reportMissingImports]
        get_historical_tokens,
        get_legal_moves_mask,
        tokenize_board,
    )
    from maia3.utils import mirror_move  # pyright: ignore[reportMissingImports]

    rt = _get_runtime()
    legal_mask = get_legal_moves_mask(board, rt.all_moves_dict)
    if not bool(legal_mask.any()):
        return {}

    history = deque(
        (tokenize_board(chess.Board(fen)) for fen in fens_history[-rt.cfg.history :]),
        maxlen=rt.cfg.history,
    )
    tokens = get_historical_tokens(
        history,
        rt.cfg,
        base=0.0,
        inc=0.0,
        clk_left_before=0.0,
        clk_ponder=0.0,
    )

    tokens = tokens.unsqueeze(0).to(rt.cfg.device)
    self_elos = torch.tensor([self_elo], dtype=torch.long, device=rt.cfg.device)
    opp_elos = torch.tensor([opp_elo], dtype=torch.long, device=rt.cfg.device)

    with torch.no_grad():
        logits_move, _, _ = rt.model(tokens, self_elos, opp_elos)

    logits = logits_move[0].float().masked_fill(~legal_mask.to(rt.cfg.device), float("-inf"))
    probs = torch.softmax(logits, dim=-1).cpu()
    legal_indices = torch.nonzero(legal_mask, as_tuple=False).flatten()

    result: dict[str, float] = {}
    for idx_t in legal_indices:
        idx = int(idx_t.item())
        move_uci = rt.idx_to_move[idx]
        if board.turn == chess.BLACK:
            move_uci = mirror_move(move_uci)
        result[move_uci] = float(probs[idx].item())

    return result


def analyze_maia(
    record: GameRecord,
    refuting_by_ply: dict[int, tuple[str, ...]] | None = None,
    played_prob_plies: Collection[int] | None = None,
) -> tuple[MaiaLayer, ...]:
    if not record.plies:
        return ()

    refuting_map = refuting_by_ply or {}
    played_set = set(played_prob_plies) if played_prob_plies else set()
    analysis: list[MaiaLayer] = []
    fen_history: list[str] = [record.plies[0].fen_before]

    for ply in record.plies:
        opp_elo = record.headers.black_elo if ply.is_white else record.headers.white_elo
        player_elo = record.headers.white_elo if ply.is_white else record.headers.black_elo

        played_prob: float | None = None
        if ply.number in played_set:
            mover_probs = predict_move_probs(
                fens_history=fen_history[-8:],
                self_elo=player_elo or DEFAULT_ELO,
                opp_elo=opp_elo or DEFAULT_ELO,
            )
            if mover_probs:
                played_prob = round(mover_probs.get(ply.uci, 0.0), 4)

        fen_history.append(ply.fen_after)

        refuting_ucis = refuting_map.get(ply.number, ())
        ref_prob: float | None = None
        if refuting_ucis:
            probs = predict_move_probs(
                fens_history=fen_history[-8:],
                self_elo=opp_elo or DEFAULT_ELO,
                opp_elo=player_elo or DEFAULT_ELO,
            )
            if probs:
                ref_prob = min(
                    1.0,
                    round(sum(probs.get(uci, 0.0) for uci in refuting_ucis), 4),
                )

        analysis.append(
            MaiaLayer(
                ply_number=ply.number,
                opponent_elo=opp_elo,
                refutation_prob=ref_prob,
                player_elo=player_elo,
                played_move_prob=played_prob,
            )
        )

    return tuple(analysis)
