import { BAD_CLASSES, MOVE_CLASS_META, resolveMoveVisual } from "./config.js";
import { state, t } from "./state.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const VB_W = 600;
const VB_H = 120;
const PAD_X = 8;
const PAD_Y = 8;
const PLOT_W = VB_W - PAD_X * 2;
const PLOT_H = VB_H - PAD_Y * 2;
const MID_Y = PAD_Y + PLOT_H / 2;
const MATE_SCORE = 10000;

let chartState = null;

export function cpToWinPct(cp) {
  const clamped = Math.max(-MATE_SCORE, Math.min(MATE_SCORE, Number(cp) || 0));
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * clamped)) - 1);
}

function cpToY(cp) {
  const winPct = cpToWinPct(cp);
  const y = PAD_Y + PLOT_H * (1 - winPct / 100);
  return Math.max(PAD_Y, Math.min(VB_H - PAD_Y, y));
}

function formatEvalText(cp) {
  if (cp === null || cp === undefined) return "0.0";
  if (Math.abs(cp) >= MATE_SCORE - 500) {
    const dist = Math.max(1, MATE_SCORE - Math.abs(cp));
    return cp > 0 ? `M${dist}` : `-M${dist}`;
  }
  const pawns = cp / 100;
  if (Math.abs(pawns) < 0.05) return "0.0";
  return pawns > 0 ? `+${pawns.toFixed(1)}` : pawns.toFixed(1);
}

function xForIndex(idx, totalPlies) {
  if (totalPlies <= 0) return PAD_X;
  return PAD_X + (idx / totalPlies) * PLOT_W;
}

function indexFromClientX(svg, clientX, totalPlies) {
  const rect = svg.getBoundingClientRect();
  if (!rect.width || totalPlies <= 0) return 0;
  const svgX = ((clientX - rect.left) / rect.width) * VB_W;
  const ratio = Math.max(0, Math.min(1, (svgX - PAD_X) / PLOT_W));
  return Math.round(ratio * totalPlies);
}

function createSvgEl(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    node.setAttribute(k, String(v));
  }
  return node;
}

function syncCursorDot() {
  if (!chartState) return;
  const { evals, totalPlies, currentChartIdx, cursorDot } = chartState;
  const evalVal = evals[currentChartIdx];
  if (evalVal === undefined) {
    cursorDot.setAttribute("visibility", "hidden");
    return;
  }
  cursorDot.setAttribute("cx", xForIndex(currentChartIdx, totalPlies).toFixed(2));
  cursorDot.setAttribute("cy", cpToY(evalVal).toFixed(2));
  cursorDot.setAttribute("visibility", "visible");
}

function redrawPaths() {
  if (!chartState) return;
  const { evals, totalPlies, areaWhite, areaBlack, linePath, leadDot, hasFullAnalysis } = chartState;

  const pts = [];
  let lastIdx = -1;
  for (let i = 0; i <= totalPlies; i++) {
    if (evals[i] === undefined) break;
    pts.push({ x: xForIndex(i, totalPlies), y: cpToY(evals[i]) });
    lastIdx = i;
  }

  if (pts.length === 0) {
    areaWhite.setAttribute("d", "");
    areaBlack.setAttribute("d", "");
    linePath.setAttribute("d", "");
    leadDot.setAttribute("visibility", "hidden");
    return;
  }

  let lineD = `M ${pts[0].x.toFixed(2)} ${pts[0].y.toFixed(2)}`;
  for (let i = 1; i < pts.length; i++) {
    lineD += ` L ${pts[i].x.toFixed(2)} ${pts[i].y.toFixed(2)}`;
  }

  const lastPt = pts[pts.length - 1];
  const firstPt = pts[0];
  const areaD = `${lineD} L ${lastPt.x.toFixed(2)} ${MID_Y} L ${firstPt.x.toFixed(2)} ${MID_Y} Z`;

  linePath.setAttribute("d", lineD);
  areaWhite.setAttribute("d", areaD);
  areaBlack.setAttribute("d", areaD);

  if (!hasFullAnalysis && lastIdx >= 0 && lastIdx < totalPlies) {
    leadDot.setAttribute("cx", lastPt.x.toFixed(2));
    leadDot.setAttribute("cy", lastPt.y.toFixed(2));
    leadDot.setAttribute("visibility", "visible");
  } else {
    leadDot.setAttribute("visibility", "hidden");
  }

  syncCursorDot();
}

function clearHoveredMarker() {
  if (!chartState || !chartState.hoveredMarker) return;
  chartState.hoveredMarker.setAttribute("r", "3.2");
  chartState.hoveredMarker.classList.remove("is-hovered");
  chartState.hoveredMarker = null;
}

function updateTooltip(chartIdx, clientX) {
  if (!chartState) return;
  const { container, svg, tooltip, hoverGuide, evals, plies, totalPlies, markersByIdx } = chartState;

  clearHoveredMarker();

  const hasEval = evals[chartIdx] !== undefined;
  const ply = chartIdx > 0 && plies ? plies[chartIdx - 1] : null;
  if (!hasEval && !ply) {
    tooltip.hidden = true;
    hoverGuide.setAttribute("visibility", "hidden");
    return;
  }

  const marker = markersByIdx.get(chartIdx);
  if (marker) {
    marker.setAttribute("r", "4.6");
    marker.classList.add("is-hovered");
    chartState.hoveredMarker = marker;
  }

  const xSvg = xForIndex(chartIdx, totalPlies);
  hoverGuide.setAttribute("x1", xSvg.toFixed(2));
  hoverGuide.setAttribute("x2", xSvg.toFixed(2));
  hoverGuide.setAttribute("visibility", "visible");

  tooltip.replaceChildren();

  const moveLabel = document.createElement("span");
  moveLabel.className = "eval-tt-move";
  if (chartIdx === 0) {
    moveLabel.textContent = "Start";
  } else if (ply) {
    const moveNum = ply.move_number || Math.floor((ply.ply_number + 1) / 2);
    moveLabel.textContent = ply.is_white ? `${moveNum}. ${ply.san}` : `${moveNum}... ${ply.san}`;
  } else {
    const moveNum = Math.floor((chartIdx + 1) / 2);
    moveLabel.textContent = chartIdx % 2 === 1 ? `${moveNum}.` : `${moveNum}...`;
  }
  tooltip.appendChild(moveLabel);

  const appendSep = () => {
    const sep = document.createElement("span");
    sep.className = "eval-tt-sep";
    sep.textContent = "·";
    tooltip.appendChild(sep);
  };

  appendSep();

  const evalSpan = document.createElement("span");
  evalSpan.className = "eval-tt-score";
  evalSpan.textContent = ply && ply.eval_text ? ply.eval_text : formatEvalText(evals[chartIdx]);
  tooltip.appendChild(evalSpan);

  if (ply) {
    const cls = ply.classification || "";
    const clsMeta = MOVE_CLASS_META[cls];
    if (clsMeta && (cls === "book" || BAD_CLASSES.has(cls))) {
      appendSep();
      const metaSpan = document.createElement("span");
      metaSpan.className = `eval-tt-class ${clsMeta.cls}`;
      const lossPart =
        BAD_CLASSES.has(cls) && typeof ply.cp_loss === "number" && ply.cp_loss > 0
          ? ` (${ply.cp_loss} cp)`
          : "";
      metaSpan.textContent = `${t(clsMeta.labelKey)}${lossPart}`;
      tooltip.appendChild(metaSpan);
    }

    const { badges } = resolveMoveVisual(ply, state.displayMode);
    for (const b of badges) {
      appendSep();
      const badgeSpan = document.createElement("span");
      badgeSpan.className = `eval-tt-badge ${b.cls}`;
      badgeSpan.textContent = t(b.labelKey);
      tooltip.appendChild(badgeSpan);
    }

    if (ply.is_sharp) {
      appendSep();
      const sharpSpan = document.createElement("span");
      sharpSpan.className = "eval-tt-sharp";
      const gapPart =
        typeof ply.pv_gap_win === "number" ? ` · Δ${ply.pv_gap_win.toFixed(1)}%` : "";
      sharpSpan.textContent = `${t("sharpLabel")}${gapPart}`;
      tooltip.appendChild(sharpSpan);
    }
  }

  tooltip.hidden = false;

  const containerRect = container.getBoundingClientRect();
  const svgRect = svg.getBoundingClientRect();
  const relX = clientX - containerRect.left;
  const ttWidth = tooltip.offsetWidth || 120;
  const clampedX = Math.max(4, Math.min(svgRect.width - ttWidth - 4, relX - ttWidth / 2));
  tooltip.style.left = `${clampedX}px`;
}

export function initChart(container, totalPlies, onSelectPly) {
  if (!container) return;

  container.replaceChildren();
  container.hidden = false;

  const svg = createSvgEl("svg", {
    viewBox: `0 0 ${VB_W} ${VB_H}`,
    class: "eval-chart-svg",
    role: "img",
    "aria-label": "Evaluation chart",
  });

  const defs = createSvgEl("defs");
  const clipWhite = createSvgEl("clipPath", { id: "eval-clip-white" });
  clipWhite.appendChild(createSvgEl("rect", { x: PAD_X, y: PAD_Y, width: PLOT_W, height: PLOT_H / 2 }));
  const clipBlack = createSvgEl("clipPath", { id: "eval-clip-black" });
  clipBlack.appendChild(createSvgEl("rect", { x: PAD_X, y: MID_Y, width: PLOT_W, height: PLOT_H / 2 }));
  defs.appendChild(clipWhite);
  defs.appendChild(clipBlack);
  svg.appendChild(defs);

  const yPlus3 = cpToY(300);
  const yMinus3 = cpToY(-300);

  const gridGroup = createSvgEl("g", { class: "eval-grid" });
  gridGroup.append(
    createSvgEl("line", {
      x1: PAD_X,
      y1: yPlus3.toFixed(2),
      x2: VB_W - PAD_X,
      y2: yPlus3.toFixed(2),
      class: "eval-grid-line",
    }),
    createSvgEl("line", {
      x1: PAD_X,
      y1: yMinus3.toFixed(2),
      x2: VB_W - PAD_X,
      y2: yMinus3.toFixed(2),
      class: "eval-grid-line",
    }),
  );

  const labelSpecs = [
    { y: yPlus3 - 3, text: "+3" },
    { y: MID_Y - 3, text: "0" },
    { y: yMinus3 + 8, text: "−3" },
  ];
  for (const lbl of labelSpecs) {
    const t = createSvgEl("text", {
      x: PAD_X + 2,
      y: lbl.y.toFixed(2),
      class: "eval-grid-label",
    });
    t.textContent = lbl.text;
    gridGroup.appendChild(t);
  }

  const baseline = createSvgEl("line", {
    x1: PAD_X,
    y1: MID_Y,
    x2: VB_W - PAD_X,
    y2: MID_Y,
    class: "eval-baseline",
  });

  const areaWhite = createSvgEl("path", {
    class: "eval-area-white",
    "clip-path": "url(#eval-clip-white)",
  });
  const areaBlack = createSvgEl("path", {
    class: "eval-area-black",
    "clip-path": "url(#eval-clip-black)",
  });
  const linePath = createSvgEl("path", { class: "eval-line" });
  const markersGroup = createSvgEl("g", { class: "eval-markers" });

  const hoverGuide = createSvgEl("line", {
    x1: PAD_X,
    y1: PAD_Y,
    x2: PAD_X,
    y2: VB_H - PAD_Y,
    class: "eval-hover-guide",
    visibility: "hidden",
  });

  const cursorLine = createSvgEl("line", {
    x1: PAD_X,
    y1: PAD_Y,
    x2: PAD_X,
    y2: VB_H - PAD_Y,
    class: "eval-cursor",
  });

  const cursorDot = createSvgEl("circle", {
    cx: PAD_X,
    cy: MID_Y,
    r: 3.6,
    class: "eval-cursor-dot",
    visibility: "hidden",
  });

  const leadDot = createSvgEl("circle", {
    cx: PAD_X,
    cy: MID_Y,
    r: 3,
    class: "eval-lead-dot",
    visibility: "hidden",
  });

  svg.append(
    areaWhite,
    areaBlack,
    gridGroup,
    baseline,
    linePath,
    leadDot,
    markersGroup,
    hoverGuide,
    cursorLine,
    cursorDot,
  );

  const tooltip = document.createElement("div");
  tooltip.className = "eval-tooltip";
  tooltip.hidden = true;

  container.append(svg, tooltip);

  chartState = {
    container,
    svg,
    tooltip,
    areaWhite,
    areaBlack,
    linePath,
    markersGroup,
    hoverGuide,
    cursorLine,
    cursorDot,
    leadDot,
    totalPlies: Math.max(1, totalPlies),
    currentChartIdx: 0,
    onSelectPly,
    evals: new Array(Math.max(1, totalPlies) + 1),
    plies: null,
    hasFullAnalysis: false,
    markersByIdx: new Map(),
    hoveredMarker: null,
  };

  svg.addEventListener("mousemove", (e) => {
    if (!chartState) return;
    const idx = indexFromClientX(svg, e.clientX, chartState.totalPlies);
    updateTooltip(idx, e.clientX);
  });

  svg.addEventListener("mouseleave", () => {
    if (!chartState) return;
    clearHoveredMarker();
    chartState.tooltip.hidden = true;
    chartState.hoverGuide.setAttribute("visibility", "hidden");
  });

  svg.addEventListener("click", (e) => {
    if (!chartState || typeof chartState.onSelectPly !== "function") return;
    const idx = indexFromClientX(svg, e.clientX, chartState.totalPlies);
    chartState.onSelectPly(idx - 1);
  });
}

export function pushEval(plyIndex, evalCp) {
  if (!chartState) return;
  if (plyIndex < 0 || plyIndex > chartState.totalPlies) return;
  chartState.evals[plyIndex] = evalCp;
  redrawPaths();
}

export function setAnalysisData(plies) {
  if (!chartState || !Array.isArray(plies)) return;
  chartState.plies = plies;
  chartState.hasFullAnalysis = true;

  if (chartState.evals[0] === undefined) {
    chartState.evals[0] = 0;
  }
  for (let i = 0; i < plies.length; i++) {
    const ply = plies[i];
    if (ply && typeof ply.eval_after === "number") {
      chartState.evals[i + 1] = ply.eval_after;
    }
  }
  redrawPaths();

  const { markersGroup, markersByIdx, totalPlies } = chartState;
  clearHoveredMarker();
  markersGroup.replaceChildren();
  markersByIdx.clear();

  for (let i = 0; i < plies.length; i++) {
    const ply = plies[i];
    if (!ply || !BAD_CLASSES.has(ply.classification)) continue;
    const chartIdx = i + 1;
    const evalVal = typeof ply.eval_after === "number" ? ply.eval_after : chartState.evals[chartIdx];
    if (evalVal === undefined) continue;

    const { primary } = resolveMoveVisual(ply, state.displayMode);
    const markerCls =
      primary && primary.key === "miss"
        ? `eval-marker ${ply.classification} badge-miss`
        : `eval-marker ${ply.classification}`;

    const cx = xForIndex(chartIdx, totalPlies);
    const cy = cpToY(evalVal);
    const dot = createSvgEl("circle", {
      cx: cx.toFixed(2),
      cy: cy.toFixed(2),
      r: 3.2,
      class: markerCls,
    });
    markersGroup.appendChild(dot);
    markersByIdx.set(chartIdx, dot);
  }
}

export function setCurrentPly(plyIndex) {
  if (!chartState) return;
  const chartIdx = Math.max(0, Math.min(chartState.totalPlies, plyIndex + 1));
  chartState.currentChartIdx = chartIdx;
  const x = xForIndex(chartIdx, chartState.totalPlies);
  chartState.cursorLine.setAttribute("x1", x.toFixed(2));
  chartState.cursorLine.setAttribute("x2", x.toFixed(2));
  syncCursorDot();
}
