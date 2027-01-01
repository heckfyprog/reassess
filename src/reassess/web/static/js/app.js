import {
  SAMPLE_PGN,
  I18N,
  BAD_CLASSES,
  STOCKFISH_BASE_MULTIPV,
  STOCKFISH_CANDIDATE_MULTIPV,
  STOCKFISH_CANDIDATE_WIN_LOSS,
} from "./config.js";
import { state, el, t } from "./state.js";
import { postParse, postAnalyze } from "./api.js";
import { BrowserStockfish } from "./stockfish.js";
import { cpToWinPct, initChart, pushEval, setAnalysisData, setCurrentPly } from "./eval-chart.js";
import {
  setStatus,
  renderPlayers,
  renderPlayerBars,
  renderMoves,
  renderCurrentPly,
  clearGameSummary,
  renderGameSummary,
} from "./panels.js";

let analysisRunId = 0;
let sfInstance = null;
let sfBusy = false;

async function getStockfish() {
  if (!sfInstance) {
    const sf = new BrowserStockfish();
    await sf.init(32);
    sfInstance = sf;
  }
  return sfInstance;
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
  if (state.analysisSide !== "both") {
    state.flipped = state.analysisSide === "black";
    if (updateBoard) {
      renderCurrentPly(null);
    }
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
    renderGameSummary();
  }
}

function initPrefs(onDisplayModeChange) {
  const savedLang = localStorage.getItem("reassess-lang");
  if (savedLang && I18N[savedLang]) {
    state.lang = savedLang;
    el.lang.value = savedLang;
  }
  el.lang.addEventListener("change", () => {
    localStorage.setItem("reassess-lang", el.lang.value);
    applyLanguage(el.lang.value);
  });

  const applyDisplayMode = (mode, rerender = true) => {
    state.displayMode = mode === "classic" ? "classic" : "coach";
    if (el.modeSeg) {
      for (const btn of el.modeSeg.querySelectorAll("button")) {
        btn.classList.toggle("active", btn.dataset.modeVal === state.displayMode);
      }
    }
    if (rerender && typeof onDisplayModeChange === "function") {
      onDisplayModeChange();
    }
  };

  const savedMode = localStorage.getItem("reassess-mode");
  applyDisplayMode(savedMode || "coach", false);
  if (el.modeSeg) {
    for (const btn of el.modeSeg.querySelectorAll("button")) {
      btn.addEventListener("click", () => {
        const val = btn.dataset.modeVal || "coach";
        localStorage.setItem("reassess-mode", val);
        applyDisplayMode(val, true);
      });
    }
  }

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
  applySide(savedSide || "white", false);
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

function matchesAnalysisSide(ply) {
  if (state.analysisSide === "white") return ply.is_white;
  if (state.analysisSide === "black") return !ply.is_white;
  return true;
}

export function startApp(hooks = {}) {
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
    setCurrentPly(state.plyIndex);
    hooks.onPlyChange?.(state.analysis, state.plyIndex);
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

    const runId = ++analysisRunId;
    if (sfBusy && sfInstance) {
      sfInstance.terminate();
      sfInstance = null;
      sfBusy = false;
    }

    state.loading = true;
    clearGameSummary();
    hooks.onAnalysisStart?.();
    setStatus(t("statusParsing"));

    try {
      const depth = Math.max(12, Math.min(24, Number(el.depth.value) || 12));

      const parsed = await postParse(pgn);
      if (runId !== analysisRunId) return;

      state.analysis = {
        headers: parsed.headers,
        initial_fen: parsed.fens[0],
        white_accuracy: null,
        black_accuracy: null,
        plies: parsed.plies.map((p) => ({
          ...p,
          move_number: Math.floor((p.ply_number + 1) / 2),
          classification: "normal",
          badges: [],
          eval_text: "0.0",
          win_percent: 50,
          cp_loss: 0,
          comment: "",
        })),
      };
      state.plyIndex = parsed.plies.length > 0 ? 0 : -1;
      if (state.analysisSide !== "both") {
        state.flipped = state.analysisSide === "black";
      }

      renderPlayers();
      renderMoves(goToPly);
      hooks.onMovesRendered?.(state.analysis);
      renderCurrentPly(null);
      initChart(el.evalChart, parsed.fens.length - 1, goToPly);
      setCurrentPly(state.plyIndex);
      hooks.onPlyChange?.(state.analysis, state.plyIndex);

      const normalizeLines = (raw) =>
        (Array.isArray(raw) ? raw : []).slice(0, 8).map((line) => ({
          eval_cp: Math.max(-10000, Math.min(10000, Math.round(Number(line.eval_cp) || 0))),
          pv: Array.isArray(line.pv) ? line.pv.slice(0, 6) : [],
        }));

      let clientEvals = [];
      try {
        setStatus(t("statusStockfishInit"));
        const sf = await getStockfish();
        if (runId !== analysisRunId) return;

        let prevEval = 0;
        for (let i = 0; i < parsed.fens.length; i++) {
          if (runId !== analysisRunId) return;

          sfBusy = true;
          const results = await sf.evaluateFen(parsed.fens[i], depth, STOCKFISH_BASE_MULTIPV);
          sfBusy = false;
          if (runId !== analysisRunId) return;

          const lines = normalizeLines(results);
          const top = lines[0];
          const rawEval = top
            ? top.eval_cp
            : Math.abs(prevEval) >= 9500
              ? Math.sign(prevEval) * 10000
              : 0;
          const evalCp = Math.max(-10000, Math.min(10000, Math.round(rawEval)));
          const pv = top ? top.pv : [];

          prevEval = evalCp;
          clientEvals.push({ eval_cp: evalCp, best_pv: pv, lines });
          setStatus(`Stockfish: ${i + 1} / ${parsed.fens.length}`);
          pushEval(i, evalCp);
        }

        const candidateIndices = [];
        const seenCandidates = new Set();
        for (let ply = 0; ply < parsed.fens.length - 1; ply++) {
          const before = clientEvals[ply];
          const after = clientEvals[ply + 1];
          if (!before || !after) continue;

          const idx = ply + 1;
          if (
            seenCandidates.has(idx) ||
            !Array.isArray(after.lines) ||
            after.lines.length === 0 ||
            !Array.isArray(after.lines[0].pv) ||
            after.lines[0].pv.length === 0
          ) {
            continue;
          }

          const playedUci = parsed.plies?.[ply]?.uci;
          const bestBeforeUci = before.lines?.[0]?.pv?.[0];
          let winLoss;
          if (playedUci && bestBeforeUci && playedUci === bestBeforeUci) {
            winLoss = 0;
          } else {
            const isWhite = parsed.fens[ply].split(" ")[1] === "w";
            const wBefore = cpToWinPct(before.eval_cp);
            const wAfter = cpToWinPct(after.eval_cp);
            const sideBefore = isWhite ? wBefore : 100 - wBefore;
            const sideAfter = isWhite ? wAfter : 100 - wAfter;
            winLoss = Math.max(0, sideBefore - sideAfter);
          }

          if (winLoss >= STOCKFISH_CANDIDATE_WIN_LOSS) {
            seenCandidates.add(idx);
            candidateIndices.push(idx);
          }
        }

        for (let k = 0; k < candidateIndices.length; k++) {
          if (runId !== analysisRunId) return;
          const idx = candidateIndices[k];
          setStatus(`${t("statusStockfishRefine")}: ${k + 1} / ${candidateIndices.length}`);

          sfBusy = true;
          const refinedRaw = await sf.evaluateFen(
            parsed.fens[idx],
            depth,
            STOCKFISH_CANDIDATE_MULTIPV,
          );
          sfBusy = false;
          if (runId !== analysisRunId) return;

          const refinedLines = normalizeLines(refinedRaw);
          if (refinedLines.length > 0) {
            clientEvals[idx] = {
              eval_cp: refinedLines[0].eval_cp,
              best_pv: refinedLines[0].pv,
              lines: refinedLines,
            };
            pushEval(idx, clientEvals[idx].eval_cp);
          }
        }
      } catch (sfErr) {
        sfBusy = false;
        if (sfInstance) {
          sfInstance.terminate();
          sfInstance = null;
        }
        if (runId !== analysisRunId) return;
        console.warn("Browser Stockfish WASM failed, falling back to server:", sfErr);
        clientEvals = null;
      }

      if (runId !== analysisRunId) return;
      hooks.onClientEvalsReady?.(clientEvals);

      setStatus(t("statusAnalyzingServer"));
      const data = await postAnalyze(pgn, depth, clientEvals);
      if (runId !== analysisRunId) return;

      state.analysis = data;
      if (state.plyIndex >= data.plies.length) {
        state.plyIndex = data.plies.length - 1;
      }
      setStatus("");
      renderPlayers();
      renderMoves(goToPly);
      hooks.onMovesRendered?.(state.analysis);
      renderCurrentPly(null);
      renderGameSummary();
      setAnalysisData(data.plies);
      setCurrentPly(state.plyIndex);
      hooks.onAnalysisComplete?.(state.analysis);
      hooks.onPlyChange?.(state.analysis, state.plyIndex);
    } catch (err) {
      if (runId === analysisRunId) {
        setStatus(err.message || t("errFailed"), true);
      }
    } finally {
      if (runId === analysisRunId) {
        state.loading = false;
      }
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
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (
      e.target.tagName === "TEXTAREA" ||
      e.target.tagName === "INPUT" ||
      e.target.tagName === "SELECT"
    ) {
      return;
    }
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

  initPrefs(() => {
    if (!state.analysis) return;
    renderMoves(goToPly);
    hooks.onMovesRendered?.(state.analysis);
    renderCurrentPly(null);
    renderGameSummary();
    setAnalysisData(state.analysis.plies);
    setCurrentPly(state.plyIndex);
  });
  initPgnDropzone();
  renderCurrentPly(null);

  return {
    goToPly,
    getState: () => state,
  };
}
