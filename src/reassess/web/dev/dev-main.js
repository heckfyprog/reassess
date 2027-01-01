import { startApp } from "/static/js/app.js?v=16";
import { initDevPanel, setDevClientEvals, renderDevPanel } from "./dev-panel.js?v=3";

document.body.classList.add("dev-mode");

const TACTICAL_CATEGORIES = new Set(["material", "motif", "threat"]);

function getMoveDevFlags(ply) {
  const notes = Array.isArray(ply.notes) ? ply.notes : [];
  const refNotes = Array.isArray(ply.refutation_notes) ? ply.refutation_notes : [];
  const hasTactics =
    (ply.tactics && Array.isArray(ply.tactics.notes) && ply.tactics.notes.length > 0) ||
    notes.some((n) => TACTICAL_CATEGORIES.has(n.category));
  const hasStrategy =
    (ply.strategy && Array.isArray(ply.strategy.notes) && ply.strategy.notes.length > 0) ||
    notes.some((n) => !TACTICAL_CATEGORIES.has(n.category));
  const hasRefutation =
    refNotes.length > 0 ||
    (ply.tactics &&
      Array.isArray(ply.tactics.refutation_notes) &&
      ply.tactics.refutation_notes.length > 0) ||
    (ply.strategy &&
      Array.isArray(ply.strategy.refutation_notes) &&
      ply.strategy.refutation_notes.length > 0);
  const hasNotes = notes.length > 0 || hasTactics || hasStrategy || hasRefutation;
  const isSharp = Boolean(ply.is_sharp);
  return { hasNotes, hasRefutation, hasTactics, hasStrategy, isSharp };
}

function decorateMoveList(analysis) {
  if (!analysis || !Array.isArray(analysis.plies)) return;
  const moveItems = document.querySelectorAll("#moves li[data-ply]");
  for (const li of moveItems) {
    const idx = Number(li.dataset.ply);
    const ply = analysis.plies[idx];
    if (!ply) continue;
    const flags = getMoveDevFlags(ply);
    if (!flags.hasNotes && !flags.isSharp) continue;

    if (flags.hasNotes) li.dataset.hasNotes = "1";
    if (flags.hasTactics) li.dataset.hasTactics = "1";
    if (flags.hasStrategy) li.dataset.hasStrategy = "1";
    if (flags.hasRefutation) li.dataset.hasRefutation = "1";

    const dots = document.createElement("span");
    dots.className = "move-dev-dots";
    dots.setAttribute("aria-hidden", "true");
    if (flags.hasTactics) {
      const d = document.createElement("i");
      d.className = "dev-dot tactics";
      dots.appendChild(d);
    }
    if (flags.hasStrategy) {
      const d = document.createElement("i");
      d.className = "dev-dot strategy";
      dots.appendChild(d);
    }
    if (flags.hasRefutation) {
      const d = document.createElement("i");
      d.className = "dev-dot refutation";
      dots.appendChild(d);
    }
    if (flags.isSharp) {
      const d = document.createElement("i");
      d.className = "dev-dot sharp";
      dots.appendChild(d);
    }
    li.appendChild(dots);
  }
}

let controller = null;

function goToNextNotePly() {
  if (!controller) return;
  const { analysis, plyIndex } = controller.getState();
  if (!analysis || !Array.isArray(analysis.plies)) return;
  const plies = analysis.plies;
  for (let i = plyIndex + 1; i < plies.length; i++) {
    if (getMoveDevFlags(plies[i]).hasNotes) {
      controller.goToPly(i);
      return;
    }
  }
  for (let i = 0; i <= plyIndex && i < plies.length; i++) {
    if (getMoveDevFlags(plies[i]).hasNotes) {
      controller.goToPly(i);
      return;
    }
  }
}

initDevPanel({ onJumpNextNote: goToNextNotePly });

controller = startApp({
  onAnalysisStart() {
    setDevClientEvals(null);
  },
  onClientEvalsReady(clientEvals) {
    setDevClientEvals(clientEvals);
  },
  onMovesRendered(analysis) {
    decorateMoveList(analysis);
  },
  onAnalysisComplete(analysis) {
    renderDevPanel(analysis, controller.getState().plyIndex);
  },
  onPlyChange(analysis, plyIndex) {
    renderDevPanel(analysis, plyIndex);
  },
});
