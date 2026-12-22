import { START_FEN, BAD_CLASSES, MOVE_GLYPHS } from "./config.js";
import { state, el, t } from "./state.js";
import { renderBoard } from "./board.js";

export function setStatus(message, isError = false) {
  if (!message) {
    el.status.hidden = true;
    el.status.textContent = "";
    el.status.classList.remove("error");
    return;
  }
  el.status.hidden = false;
  el.status.textContent = message;
  el.status.classList.toggle("error", isError);
}

function createPlayerLine(icon, name, elo, accuracy) {
  const div = document.createElement("div");
  div.append(document.createTextNode(`${icon} `));

  const bold = document.createElement("b");
  bold.textContent = `${name}${elo}`;
  div.appendChild(bold);

  div.append(document.createTextNode(" — "));

  const acc = document.createElement("span");
  acc.className = "acc";
  acc.textContent = `${accuracy}%`;
  div.appendChild(acc);

  return div;
}

export function renderPlayers() {
  if (!state.analysis) {
    el.players.hidden = true;
    return;
  }
  const h = state.analysis.headers;
  const wElo = !state.hideRatings && h.white_elo ? ` (${h.white_elo})` : "";
  const bElo = !state.hideRatings && h.black_elo ? ` (${h.black_elo})` : "";

  el.players.replaceChildren(
    createPlayerLine("⬜", h.white, wElo, state.analysis.white_accuracy),
    createPlayerLine("⬛", h.black, bElo, state.analysis.black_accuracy),
  );
  el.players.hidden = false;
}

function getClocksAtPly(plies, plyIndex) {
  let whiteClock = null;
  let blackClock = null;
  let hasAnyClock = false;

  for (const p of plies) {
    if (p.clock_text) {
      hasAnyClock = true;
      break;
    }
  }
  if (!hasAnyClock) {
    return { whiteClock: null, blackClock: null };
  }

  for (const p of plies) {
    if (p.is_white && whiteClock === null && p.clock_text) whiteClock = p.clock_text;
    if (!p.is_white && blackClock === null && p.clock_text) blackClock = p.clock_text;
    if (whiteClock && blackClock) break;
  }

  for (let i = 0; i <= plyIndex; i++) {
    const p = plies[i];
    if (!p || !p.clock_text) continue;
    if (p.is_white) whiteClock = p.clock_text;
    else blackClock = p.clock_text;
  }

  return { whiteClock, blackClock };
}

function fillPlayerBar(barEl, color, name, elo, clockText, isTurn) {
  barEl.replaceChildren();
  barEl.hidden = false;

  const meta = document.createElement("div");
  meta.className = "player-meta";

  const dot = document.createElement("span");
  dot.className = `player-dot ${color}`;
  meta.appendChild(dot);

  const nameSpan = document.createElement("span");
  nameSpan.className = "player-name";
  nameSpan.textContent = name;
  meta.appendChild(nameSpan);

  if (!state.hideRatings && elo) {
    const eloSpan = document.createElement("span");
    eloSpan.className = "player-elo";
    eloSpan.textContent = `(${elo})`;
    meta.appendChild(eloSpan);
  }

  barEl.appendChild(meta);

  if (clockText) {
    const clockSpan = document.createElement("span");
    clockSpan.className = `player-clock${isTurn ? " active" : ""}`;
    clockSpan.textContent = clockText;
    barEl.appendChild(clockSpan);
  }
}

export function renderPlayerBars() {
  if (!state.analysis) {
    el.playerTop.hidden = true;
    el.playerBottom.hidden = true;
    return;
  }

  const h = state.analysis.headers;
  const plies = state.analysis.plies;
  const { whiteClock, blackClock } = getClocksAtPly(plies, state.plyIndex);
  const whiteTurn = state.plyIndex < 0 ? true : !plies[state.plyIndex].is_white;

  const whiteData = ["white", h.white, h.white_elo, whiteClock, whiteTurn];
  const blackData = ["black", h.black, h.black_elo, blackClock, !whiteTurn];

  const topData = state.flipped ? whiteData : blackData;
  const bottomData = state.flipped ? blackData : whiteData;

  fillPlayerBar(el.playerTop, ...topData);
  fillPlayerBar(el.playerBottom, ...bottomData);
}

function createMoveItem(ply, index, onSelectPly) {
  const li = document.createElement("li");
  const glyph = MOVE_GLYPHS[ply.classification] || "";
  li.textContent = `${ply.san}${glyph}`;
  li.className = ply.classification;
  if (index === state.plyIndex) {
    li.classList.add("active");
  }
  li.dataset.index = String(index);
  li.addEventListener("click", () => onSelectPly(index));
  return li;
}

export function renderMoves(onSelectPly) {
  if (!state.analysis) {
    el.moves.replaceChildren();
    return;
  }

  const plies = state.analysis.plies;
  const frag = document.createDocumentFragment();

  for (let i = 0; i < plies.length; i += 2) {
    const whitePly = plies[i];
    const blackPly = plies[i + 1];

    const numLi = document.createElement("li");
    numLi.className = "num";
    numLi.textContent = String(whitePly.move_number);
    frag.appendChild(numLi);

    frag.appendChild(createMoveItem(whitePly, i, onSelectPly));

    if (blackPly) {
      frag.appendChild(createMoveItem(blackPly, i + 1, onSelectPly));
    } else {
      const emptyLi = document.createElement("li");
      emptyLi.className = "num";
      frag.appendChild(emptyLi);
    }
  }

  el.moves.replaceChildren(frag);
}

export function renderCurrentPly(animInfo = null) {
  if (!state.analysis) {
    renderBoard(START_FEN, null, null, null);
    renderPlayerBars();
    el.evalText.textContent = "0.0";
    el.evalBar.style.height = "50%";
    return;
  }

  const plies = state.analysis.plies;
  const activeEls = el.moves.querySelectorAll("li.active");
  for (const node of activeEls) node.classList.remove("active");

  renderPlayerBars();

  if (state.plyIndex < 0) {
    renderBoard(state.analysis.initial_fen, null, animInfo, null);
    el.evalText.textContent = "0.0";
    el.evalBar.style.height = "50%";
    el.info.textContent = t("infoStart");
    return;
  }

  const ply = plies[state.plyIndex];
  const arrowUci =
    BAD_CLASSES.has(ply.classification) && ply.best_pv_uci && ply.best_pv_uci.length > 0
      ? ply.best_pv_uci[0]
      : null;

  renderBoard(ply.fen_after, ply.uci, animInfo, arrowUci);
  el.evalText.textContent = ply.eval_text;
  el.evalBar.style.height = `${Math.max(2, Math.min(98, ply.win_percent))}%`;

  el.info.replaceChildren();
  const verdict = document.createElement("div");
  verdict.className = `info-verdict ${ply.classification}`;
  verdict.textContent =
    BAD_CLASSES.has(ply.classification) && ply.best_move
      ? `${ply.classification} (${ply.best_move})`
      : ply.classification;
  el.info.appendChild(verdict);

  if (ply.comment) {
    const body = document.createElement("div");
    body.className = "info-body";
    body.textContent = ply.comment;
    el.info.appendChild(body);
  }

  const activeMove = el.moves.querySelector(`li[data-index="${state.plyIndex}"]`);
  if (activeMove) {
    activeMove.classList.add("active");
    activeMove.scrollIntoView({ block: "nearest" });
  }
}
