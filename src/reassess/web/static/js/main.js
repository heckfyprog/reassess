import { SAMPLE_PGN, I18N, BAD_CLASSES } from "./config.js";
import { state, el, t } from "./state.js";
import { postAnalyze } from "./api.js";
import {
  setStatus,
  renderPlayers,
  renderPlayerBars,
  renderMoves,
  renderCurrentPly,
} from "./panels.js";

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
    const data = await postAnalyze(pgn, depth);
    state.analysis = data;
    state.plyIndex = data.plies.length > 0 ? 0 : -1;
    if (state.analysisSide !== "both") {
      state.flipped = state.analysisSide === "black";
    }
    setStatus("");
    renderPlayers();
    renderMoves(goToPly);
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
  if (e.ctrlKey || e.metaKey || e.altKey) return;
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
renderCurrentPly(null);
