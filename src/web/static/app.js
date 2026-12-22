const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const SAMPLE_PGN = `[Event "Sample Game"]
[White "Player 1"]
[Black "Player 2"]
[WhiteElo "1500"]
[BlackElo "1500"]
[Result "1-0"]

1. e4 { [%clk 0:05:00] } 1... e5 { [%clk 0:05:00] } 2. Nf3 { [%clk 0:04:58] } 2... Nc6 { [%clk 0:04:57] } 3. Bc4 { [%clk 0:04:55] } 3... Bc5 { [%clk 0:04:54] } 4. c3 { [%clk 0:04:52] } 4... Nf6 { [%clk 0:04:50] } 5. d4 { [%clk 0:04:48] } 5... exd4 { [%clk 0:04:45] } 6. cxd4 { [%clk 0:04:46] } 6... Bb4+ { [%clk 0:04:41] } 7. Bd2 { [%clk 0:04:40] } 7... Nxe4 { [%clk 0:04:36] } 8. Bxb4 { [%clk 0:04:38] } 8... Nxb4 { [%clk 0:04:33] } 9. Bxf7+ { [%clk 0:04:35] } 9... Kxf7 { [%clk 0:04:28] } 10. Qb3+ { [%clk 0:04:32] } 10... d5 { [%clk 0:04:22] } 11. Ne5+ { [%clk 0:04:29] } 11... Ke6 { [%clk 0:04:15] } 12. Qxb4 { [%clk 0:04:26] } 1-0`;

const I18N = {
  en: {
    pageTitle: "Game Analysis | Reassess",
    navAnalysis: "Analysis",
    themeSystem: "Auto",
    themeDark: "Dark",
    themeLight: "Light",
    themeSystemTitle: "System theme",
    themeDarkTitle: "Dark theme",
    themeLightTitle: "Light theme",
    importTitle: "Import Game",
    pgnPlaceholder: "Paste PGN or drop a .pgn file...",
    pgnDropHint: "Drop .pgn or",
    pgnBrowse: "choose file",
    depthLabel: "Stockfish depth",
    sideLabel: "Perspective",
    sideWhite: "White",
    sideBlack: "Black",
    sideBoth: "Both",
    analyzeBtn: "Analyze",
    sampleBtn: "Load sample",
    coordsLabel: "Coordinates",
    coordsInside: "Inside (edge)",
    coordsOutside: "Outside (edge)",
    coordsSquares: "Every square",
    coordsOff: "Off",
    arrowsLabel: "Refutation arrows",
    hideRatingsLabel: "Hide ratings",
    gaugeTitle: "Position evaluation",
    infoEmpty: "Paste a PGN on the left and click Analyze.",
    infoStart: "Select a move or press arrow keys.",
    btnPrevBad: "Previous inaccuracy / mistake / blunder",
    btnPrev: "Previous move (←)",
    btnNext: "Next move (→)",
    btnNextBad: "Next inaccuracy / mistake / blunder",
    btnFlip: "Flip board (F)",
    errEmptyPgn: "Paste a game PGN or drop a .pgn file before analyzing.",
    statusAnalyzing: "Analyzing game (Stockfish + Maia + imbalances)...",
    errServer: "Server error",
    errFailed: "Failed to run analysis.",
  },
};

const PIECE_CLASS = {
  K: "wK", Q: "wQ", R: "wR", B: "wB", N: "wN", P: "wP",
  k: "bK", q: "bQ", r: "bR", b: "bB", n: "bN", p: "bP",
};

const FILES = "abcdefgh";
const BAD_CLASSES = new Set(["inaccuracy", "mistake", "blunder"]);
const MOVE_GLYPHS = {
  great: "!",
  inaccuracy: "?!",
  mistake: "?",
  blunder: "??",
};

const state = {
  analysis: null,
  plyIndex: -1,
  flipped: false,
  loading: false,
  coordsMode: "inside",
  showArrows: true,
  hideRatings: false,
  analysisSide: "white",
  lang: "en",
  theme: "system",
};

const el = {
  lang: document.getElementById("lang"),
  themeSeg: document.getElementById("theme-seg"),
  sideSeg: document.getElementById("side-seg"),
  pgnBox: document.getElementById("pgn-box"),
  pgn: document.getElementById("pgn"),
  pgnFileBtn: document.getElementById("pgn-file-btn"),
  pgnFile: document.getElementById("pgn-file"),
  depth: document.getElementById("depth"),
  depthVal: document.getElementById("depth-val"),
  go: document.getElementById("go"),
  sample: document.getElementById("sample"),
  status: document.getElementById("status"),
  players: document.getElementById("players"),
  playerTop: document.getElementById("player-top"),
  playerBottom: document.getElementById("player-bottom"),
  boardShell: document.getElementById("board-shell"),
  coordsRanks: document.getElementById("coords-ranks"),
  coordsFiles: document.getElementById("coords-files"),
  board: document.getElementById("board"),
  evalBar: document.getElementById("eval-bar"),
  evalText: document.getElementById("eval-text"),
  moves: document.getElementById("moves"),
  info: document.getElementById("info"),
  prevBad: document.getElementById("prev-bad"),
  prev: document.getElementById("prev"),
  next: document.getElementById("next"),
  nextBad: document.getElementById("next-bad"),
  flip: document.getElementById("flip"),
  coordsMode: document.getElementById("coords-mode"),
  showArrows: document.getElementById("show-arrows"),
  hideRatings: document.getElementById("hide-ratings"),
};

function t(key) {
  const dict = I18N[state.lang] || I18N.en;
  return dict[key] || I18N.en[key] || key;
}

function applyTheme(theme) {
  state.theme = ["system", "dark", "light"].includes(theme) ? theme : "system";
  document.documentElement.dataset.theme = state.theme;
  for (const btn of el.themeSeg.querySelectorAll("button")) {
    btn.classList.toggle("active", btn.dataset.themeVal === state.theme);
  }
}

function applySide(side, updateBoard = true) {
  state.analysisSide = ["white", "black", "both"].includes(side) ? side : "white";
  for (const btn of el.sideSeg.querySelectorAll("button")) {
    btn.classList.toggle("active", btn.dataset.sideVal === state.analysisSide);
  }
  if (updateBoard && state.analysisSide !== "both") {
    state.flipped = state.analysisSide === "black";
    renderCurrentPly(null);
  }
}

function applyLanguage(lang) {
  state.lang = I18N[lang] ? lang : "en";
  document.documentElement.lang = state.lang;
  document.title = t("pageTitle");

  for (const node of document.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.dataset.i18n);
  }
  for (const node of document.querySelectorAll("[data-i18n-placeholder]")) {
    node.placeholder = t(node.dataset.i18nPlaceholder);
  }
  for (const node of document.querySelectorAll("[data-i18n-title]")) {
    node.title = t(node.dataset.i18nTitle);
  }

  if (state.analysis) {
    renderCurrentPly(null);
  }
}

function initPrefs() {
  const savedLang = localStorage.getItem("reassess-lang");
  if (savedLang && I18N[savedLang]) {
    state.lang = savedLang;
    el.lang.value = savedLang;
  }
  el.lang.addEventListener("change", () => {
    localStorage.setItem("reassess-lang", el.lang.value);
    applyLanguage(el.lang.value);
  });

  const savedTheme = localStorage.getItem("reassess-theme");
  applyTheme(savedTheme || "system");
  for (const btn of el.themeSeg.querySelectorAll("button")) {
    btn.addEventListener("click", () => {
      const val = btn.dataset.themeVal || "system";
      localStorage.setItem("reassess-theme", val);
      applyTheme(val);
    });
  }

  el.depthVal.textContent = el.depth.value;
  el.depth.addEventListener("input", () => {
    el.depthVal.textContent = el.depth.value;
  });

  const savedSide = localStorage.getItem("reassess-side");
  applySide(savedSide || "white", true);
  for (const btn of el.sideSeg.querySelectorAll("button")) {
    btn.addEventListener("click", () => {
      const val = btn.dataset.sideVal || "white";
      localStorage.setItem("reassess-side", val);
      applySide(val, true);
    });
  }

  const savedCoords = localStorage.getItem("reassess-coords");
  if (savedCoords && ["inside", "outside", "squares", "off"].includes(savedCoords)) {
    state.coordsMode = savedCoords;
    el.coordsMode.value = savedCoords;
  }
  el.coordsMode.addEventListener("change", () => {
    state.coordsMode = el.coordsMode.value;
    localStorage.setItem("reassess-coords", state.coordsMode);
    renderCurrentPly(null);
  });

  const savedArrows = localStorage.getItem("reassess-arrows");
  if (savedArrows !== null) {
    state.showArrows = savedArrows === "true";
    el.showArrows.checked = state.showArrows;
  }
  el.showArrows.addEventListener("change", () => {
    state.showArrows = el.showArrows.checked;
    localStorage.setItem("reassess-arrows", String(state.showArrows));
    renderCurrentPly(null);
  });

  const savedHideRatings = localStorage.getItem("reassess-hide-ratings");
  if (savedHideRatings !== null) {
    state.hideRatings = savedHideRatings === "true";
    el.hideRatings.checked = state.hideRatings;
  }
  el.hideRatings.addEventListener("change", () => {
    state.hideRatings = el.hideRatings.checked;
    localStorage.setItem("reassess-hide-ratings", String(state.hideRatings));
    renderPlayers();
    renderPlayerBars();
  });

  applyLanguage(state.lang);
}

function initPgnDropzone() {
  el.pgnFileBtn.addEventListener("click", () => el.pgnFile.click());

  el.pgnFile.addEventListener("change", async () => {
    const file = el.pgnFile.files && el.pgnFile.files[0];
    if (!file) return;
    el.pgn.value = await file.text();
    el.pgnFile.value = "";
    setStatus("");
  });

  for (const evtName of ["dragenter", "dragover"]) {
    el.pgnBox.addEventListener(evtName, (e) => {
      e.preventDefault();
      el.pgnBox.classList.add("dragover");
    });
  }
  for (const evtName of ["dragleave", "drop"]) {
    el.pgnBox.addEventListener(evtName, (e) => {
      e.preventDefault();
      el.pgnBox.classList.remove("dragover");
    });
  }
  el.pgnBox.addEventListener("drop", async (e) => {
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!file) return;
    el.pgn.value = await file.text();
    setStatus("");
  });
}

function squareToRC(sq) {
  if (!sq || sq.length < 2) return null;
  const col = FILES.indexOf(sq[0]);
  const row = 8 - Number(sq[1]);
  if (col < 0 || Number.isNaN(row) || row < 0 || row > 7) return null;
  return { row, col };
}

function uciToMove(uci) {
  if (!uci || uci.length < 4) return null;
  const from = squareToRC(uci.slice(0, 2));
  const to = squareToRC(uci.slice(2, 4));
  if (!from || !to) return null;
  return { from, to };
}

function visualRC(row, col) {
  return {
    r: state.flipped ? 7 - row : row,
    c: state.flipped ? 7 - col : col,
  };
}

function squareTransform(row, col) {
  const { r, c } = visualRC(row, col);
  return `translate(${c * 100}%, ${r * 100}%)`;
}

function buildAnimMap(animInfo) {
  const map = new Map();
  if (!animInfo || !animInfo.uci) return map;
  const mv = uciToMove(animInfo.uci);
  if (!mv) return map;

  const isForward = animInfo.direction > 0;
  const start = isForward ? mv.from : mv.to;
  const end = isForward ? mv.to : mv.from;
  map.set(`${end.row},${end.col}`, start);

  if (animInfo.piece && animInfo.piece.toLowerCase() === "k" && Math.abs(mv.from.col - mv.to.col) === 2) {
    const rankRow = mv.from.row;
    const rookFromCol = mv.to.col === 6 ? 7 : 0;
    const rookToCol = mv.to.col === 6 ? 5 : 3;
    const rStart = isForward ? { row: rankRow, col: rookFromCol } : { row: rankRow, col: rookToCol };
    const rEnd = isForward ? { row: rankRow, col: rookToCol } : { row: rankRow, col: rookFromCol };
    map.set(`${rEnd.row},${rEnd.col}`, rStart);
  }
  return map;
}

function renderOutsideCoords() {
  const showOutside = state.coordsMode === "outside";
  el.boardShell.classList.toggle("has-outside", showOutside);
  if (!showOutside) {
    el.coordsRanks.replaceChildren();
    el.coordsFiles.replaceChildren();
    return;
  }

  const ranksFrag = document.createDocumentFragment();
  const filesFrag = document.createDocumentFragment();
  for (let i = 0; i < 8; i++) {
    const rankSpan = document.createElement("span");
    rankSpan.textContent = String(state.flipped ? i + 1 : 8 - i);
    ranksFrag.appendChild(rankSpan);

    const fileSpan = document.createElement("span");
    fileSpan.textContent = FILES[state.flipped ? 7 - i : i];
    filesFrag.appendChild(fileSpan);
  }
  el.coordsRanks.replaceChildren(ranksFrag);
  el.coordsFiles.replaceChildren(filesFrag);
}

function appendInsideOrSquareCoords(frag) {
  if (state.coordsMode === "off" || state.coordsMode === "outside") return;

  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 8; col++) {
      const { r, c } = visualRC(row, col);
      const isLight = (row + col) % 2 === 0;
      const rankChar = String(8 - row);
      const fileChar = FILES[col];

      if (state.coordsMode === "squares") {
        const cell = document.createElement("div");
        cell.className = `sq-coord ${isLight ? "light" : "dark"}`;
        cell.style.transform = squareTransform(row, col);
        const sqLabel = document.createElement("span");
        sqLabel.className = "c-sq";
        sqLabel.textContent = `${fileChar}${rankChar}`;
        cell.appendChild(sqLabel);
        frag.appendChild(cell);
      } else if (state.coordsMode === "inside") {
        const showRank = c === 0;
        const showFile = r === 7;
        if (!showRank && !showFile) continue;

        const cell = document.createElement("div");
        cell.className = `sq-coord ${isLight ? "light" : "dark"}`;
        cell.style.transform = squareTransform(row, col);
        if (showRank) {
          const rs = document.createElement("span");
          rs.className = "c-rank";
          rs.textContent = rankChar;
          cell.appendChild(rs);
        }
        if (showFile) {
          const fs = document.createElement("span");
          fs.className = "c-file";
          fs.textContent = fileChar;
          cell.appendChild(fs);
        }
        frag.appendChild(cell);
      }
    }
  }
}

function buildArrowSvg(arrowUci) {
  if (!state.showArrows || !arrowUci) return null;
  const mv = uciToMove(arrowUci);
  if (!mv) return null;

  const fromV = visualRC(mv.from.row, mv.from.col);
  const toV = visualRC(mv.to.row, mv.to.col);

  const x1 = fromV.c * 100 + 50;
  const y1 = fromV.r * 100 + 50;
  const x2 = toV.c * 100 + 50;
  const y2 = toV.r * 100 + 50;

  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 1) return null;

  const ux = dx / len;
  const uy = dy / len;
  const endX = x2 - ux * 18;
  const endY = y2 - uy * 18;
  const startX = x1 + ux * 14;
  const startY = y1 + uy * 14;

  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 800 800");
  svg.setAttribute("class", "arrows");

  const defs = document.createElementNS(ns, "defs");
  const marker = document.createElementNS(ns, "marker");
  marker.setAttribute("id", "refutation-head");
  marker.setAttribute("markerWidth", "4");
  marker.setAttribute("markerHeight", "4");
  marker.setAttribute("refX", "2.4");
  marker.setAttribute("refY", "2");
  marker.setAttribute("orient", "auto");

  const poly = document.createElementNS(ns, "polygon");
  poly.setAttribute("points", "0 0, 4 2, 0 4");
  poly.setAttribute("fill", "rgba(229, 57, 53, 0.88)");
  marker.appendChild(poly);
  defs.appendChild(marker);
  svg.appendChild(defs);

  const line = document.createElementNS(ns, "line");
  line.setAttribute("x1", String(startX));
  line.setAttribute("y1", String(startY));
  line.setAttribute("x2", String(endX));
  line.setAttribute("y2", String(endY));
  line.setAttribute("stroke", "rgba(229, 57, 53, 0.88)");
  line.setAttribute("stroke-width", "14");
  line.setAttribute("stroke-linecap", "round");
  line.setAttribute("marker-end", "url(#refutation-head)");
  svg.appendChild(line);

  return svg;
}

function renderBoard(fen, lastUci = null, animInfo = null, arrowUci = null) {
  renderOutsideCoords();

  const boardPart = (fen || START_FEN).split(" ")[0];
  const rows = boardPart.split("/");
  const frag = document.createDocumentFragment();
  const animMap = buildAnimMap(animInfo);
  const animatedPieces = [];

  const lastMv = uciToMove(lastUci);
  if (lastMv) {
    for (const sq of [lastMv.from, lastMv.to]) {
      const hl = document.createElement("div");
      hl.className = "sq-hl";
      hl.style.transform = squareTransform(sq.row, sq.col);
      frag.appendChild(hl);
    }
  }

  for (let row = 0; row < 8; row++) {
    let col = 0;
    for (const ch of rows[row] || "") {
      if (ch >= "1" && ch <= "8") {
        col += Number(ch);
      } else {
        const cls = PIECE_CLASS[ch];
        if (cls) {
          const piece = document.createElement("i");
          piece.className = `piece ${cls}`;
          const fromSq = animMap.get(`${row},${col}`);
          if (fromSq) {
            piece.style.transform = squareTransform(fromSq.row, fromSq.col);
            animatedPieces.push({
              el: piece,
              targetTransform: squareTransform(row, col),
            });
          } else {
            piece.style.transform = squareTransform(row, col);
          }
          frag.appendChild(piece);
        }
        col += 1;
      }
    }
  }

  appendInsideOrSquareCoords(frag);

  const arrowSvg = buildArrowSvg(arrowUci);
  if (arrowSvg) {
    frag.appendChild(arrowSvg);
  }

  el.board.replaceChildren(frag);

  if (animatedPieces.length > 0) {
    void el.board.offsetWidth;
    requestAnimationFrame(() => {
      for (const item of animatedPieces) {
        item.el.classList.add("anim");
        item.el.style.transform = item.targetTransform;
      }
    });
  }
}

function renderMoves() {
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

    frag.appendChild(createMoveItem(whitePly, i));

    if (blackPly) {
      frag.appendChild(createMoveItem(blackPly, i + 1));
    } else {
      const emptyLi = document.createElement("li");
      emptyLi.className = "num";
      frag.appendChild(emptyLi);
    }
  }

  el.moves.replaceChildren(frag);
}

function createMoveItem(ply, index) {
  const li = document.createElement("li");
  const glyph = MOVE_GLYPHS[ply.classification] || "";
  li.textContent = `${ply.san}${glyph}`;
  li.className = ply.classification;
  if (index === state.plyIndex) {
    li.classList.add("active");
  }
  li.dataset.index = String(index);
  li.addEventListener("click", () => goToPly(index));
  return li;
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

  // Fallback to first recorded clock for each side before their first move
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

function renderPlayerBars() {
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

function renderCurrentPly(animInfo = null) {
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

  const lines = ply.summary_lines || [];
  el.info.replaceChildren();
  if (lines.length > 0) {
    const verdict = document.createElement("div");
    verdict.className = `info-verdict ${ply.classification}`;
    verdict.textContent = lines[0];
    el.info.appendChild(verdict);
    if (lines.length > 1) {
      const body = document.createElement("div");
      body.className = "info-body";
      body.textContent = lines.slice(1).join("\n");
      el.info.appendChild(body);
    }
  }

  const activeMove = el.moves.querySelector(`li[data-index="${state.plyIndex}"]`);
  if (activeMove) {
    activeMove.classList.add("active");
    activeMove.scrollIntoView({ block: "nearest" });
  }
}

function renderPlayers() {
  if (!state.analysis) {
    el.players.hidden = true;
    return;
  }
  const h = state.analysis.headers;
  const wElo = !state.hideRatings && h.white_elo ? ` (${h.white_elo})` : "";
  const bElo = !state.hideRatings && h.black_elo ? ` (${h.black_elo})` : "";
  el.players.innerHTML = "";

  const wDiv = document.createElement("div");
  wDiv.innerHTML = `⬜ <b>${escapeHtml(h.white)}${wElo}</b> — <span class="acc">${state.analysis.white_accuracy}%</span>`;
  const bDiv = document.createElement("div");
  bDiv.innerHTML = `⬛ <b>${escapeHtml(h.black)}${bElo}</b> — <span class="acc">${state.analysis.black_accuracy}%</span>`;
  el.players.append(wDiv, bDiv);
  el.players.hidden = false;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

function setStatus(message, isError = false) {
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

function goToPly(index) {
  if (!state.analysis) return;
  const maxIndex = state.analysis.plies.length - 1;
  const target = Math.max(-1, Math.min(maxIndex, index));
  if (target === state.plyIndex) return;

  let animInfo = null;
  if (target === state.plyIndex + 1) {
    const movedPly = state.analysis.plies[target];
    animInfo = { uci: movedPly.uci, piece: movedPly.piece, direction: 1 };
  } else if (target === state.plyIndex - 1) {
    const undonePly = state.analysis.plies[state.plyIndex];
    animInfo = { uci: undonePly.uci, piece: undonePly.piece, direction: -1 };
  }

  state.plyIndex = target;
  renderCurrentPly(animInfo);
}

function matchesAnalysisSide(ply) {
  if (state.analysisSide === "white") return ply.is_white;
  if (state.analysisSide === "black") return !ply.is_white;
  return true;
}

function goToBadPly(direction) {
  if (!state.analysis) return;
  const plies = state.analysis.plies;
  if (direction > 0) {
    for (let i = state.plyIndex + 1; i < plies.length; i++) {
      if (BAD_CLASSES.has(plies[i].classification) && matchesAnalysisSide(plies[i])) {
        goToPly(i);
        return;
      }
    }
  } else {
    for (let i = state.plyIndex - 1; i >= 0; i--) {
      if (BAD_CLASSES.has(plies[i].classification) && matchesAnalysisSide(plies[i])) {
        goToPly(i);
        return;
      }
    }
  }
}

async function analyzeGame() {
  const pgn = el.pgn.value.trim();
  if (!pgn) {
    setStatus(t("errEmptyPgn"), true);
    return;
  }
  if (state.loading) return;

  state.loading = true;
  el.go.disabled = true;
  setStatus(t("statusAnalyzing"));

  try {
    const depth = Math.max(12, Math.min(24, Number(el.depth.value) || 12));
    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pgn, depth }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      throw new Error(data.detail || `${t("errServer")} (${resp.status})`);
    }
    state.analysis = data;
    state.plyIndex = data.plies.length > 0 ? 0 : -1;
    if (state.analysisSide !== "both") {
      state.flipped = state.analysisSide === "black";
    }
    setStatus("");
    renderPlayers();
    renderMoves();
    renderCurrentPly(null);
  } catch (err) {
    setStatus(err.message || t("errFailed"), true);
  } finally {
    state.loading = false;
    el.go.disabled = false;
  }
}

el.go.addEventListener("click", analyzeGame);
el.sample.addEventListener("click", () => {
  el.pgn.value = SAMPLE_PGN;
  setStatus("");
});
el.prevBad.addEventListener("click", () => goToBadPly(-1));
el.prev.addEventListener("click", () => goToPly(state.plyIndex - 1));
el.next.addEventListener("click", () => goToPly(state.plyIndex + 1));
el.nextBad.addEventListener("click", () => goToBadPly(1));
el.flip.addEventListener("click", () => {
  state.flipped = !state.flipped;
  renderCurrentPly(null);
});

document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  if (e.key === "ArrowLeft") {
    e.preventDefault();
    goToPly(state.plyIndex - 1);
  } else if (e.key === "ArrowRight") {
    e.preventDefault();
    goToPly(state.plyIndex + 1);
  } else if (e.key === "Home") {
    e.preventDefault();
    goToPly(-1);
  } else if (e.key === "End" && state.analysis) {
    e.preventDefault();
    goToPly(state.analysis.plies.length - 1);
  } else if (e.key.toLowerCase() === "f") {
    state.flipped = !state.flipped;
    renderCurrentPly(null);
  }
});

initPrefs();
initPgnDropzone();
renderBoard(START_FEN, null, null, null);
