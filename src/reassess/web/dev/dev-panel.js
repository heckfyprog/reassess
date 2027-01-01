const TACTICAL_CATEGORIES = new Set(["material", "motif", "threat"]);

let activeTab = "structured";
let devClientEvals = null;
let lastAnalysis = null;
let lastPlyIndex = -1;
let onJumpNextNoteCb = null;

function elRef(id) {
  return document.getElementById(id);
}

export function setDevClientEvals(clientEvals) {
  devClientEvals = Array.isArray(clientEvals) ? clientEvals : null;
  if (lastAnalysis) {
    renderDevPanel(lastAnalysis, lastPlyIndex);
  }
}

export function initDevPanel({ onJumpNextNote } = {}) {
  onJumpNextNoteCb = onJumpNextNote || null;
  renderDevPanel(null, -1);
}

async function copyTextWithFeedback(btn, text) {
  const orig = btn.textContent;
  try {
    await navigator.clipboard.writeText(text);
    btn.textContent = "Copied";
    setTimeout(() => {
      btn.textContent = orig;
    }, 1100);
  } catch {
    btn.textContent = "Failed";
    setTimeout(() => {
      btn.textContent = orig;
    }, 1100);
  }
}

function downloadJson(filename, obj) {
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function fmtVal(val) {
  if (val === null || val === undefined || val === "") return "—";
  if (typeof val === "boolean") return val ? "true" : "false";
  return String(val);
}

function formatCpEval(cp) {
  if (cp === null || cp === undefined || Number.isNaN(Number(cp))) return "—";
  const num = Number(cp);
  if (Math.abs(num) >= 9500) {
    const dist = Math.max(1, 10000 - Math.abs(num));
    return num > 0 ? `#${dist}` : `-#${dist}`;
  }
  const pawns = num / 100;
  return pawns >= 0 ? `+${pawns.toFixed(2)}` : pawns.toFixed(2);
}

function createSharpRow(isSharp) {
  const row = document.createElement("div");
  row.className = "dev-row";

  const k = document.createElement("span");
  k.className = "dev-row-k";
  k.textContent = "is_sharp";

  if (isSharp) {
    const pill = document.createElement("span");
    pill.className = "dev-sharp-pill is-sharp";
    pill.textContent = "true";
    row.append(k, pill);
  } else {
    const v = document.createElement("span");
    v.className = "dev-row-v is-muted";
    v.textContent = "false";
    row.append(k, v);
  }
  return row;
}

function createWasmLinesGroup(label, evalObj) {
  const lines = evalObj && Array.isArray(evalObj.lines) ? evalObj.lines : [];
  if (lines.length === 0) return null;

  const group = document.createElement("div");
  group.className = "dev-wasm-lines-group";

  const head = document.createElement("div");
  head.className = "dev-wasm-lines-head";
  head.textContent = `${label} (${lines.length})`;
  group.appendChild(head);

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const row = document.createElement("code");
    row.className = "dev-wasm-line";
    const pvText = Array.isArray(line.pv) && line.pv.length > 0 ? ` ${line.pv.slice(0, 6).join(" ")}` : "";
    row.textContent = `#${i + 1} ${formatCpEval(line.eval_cp)}${pvText}`;
    group.appendChild(row);
  }

  return group;
}

function isMutedValue(val) {
  return val === null || val === undefined || val === "" || val === 0 || val === "—";
}

function createScoringRow(label, value, highlightNonZero = false) {
  const row = document.createElement("div");
  row.className = "dev-row";

  const k = document.createElement("span");
  k.className = "dev-row-k";
  k.textContent = label;

  const v = document.createElement("span");
  const muted = isMutedValue(value);
  v.className = `dev-row-v${muted ? " is-muted" : highlightNonZero ? " is-signal" : ""}`;
  v.textContent = fmtVal(value);

  row.append(k, v);
  return row;
}

function createFenRow(label, fen) {
  const row = document.createElement("div");
  row.className = "dev-fen-row";

  const k = document.createElement("span");
  k.className = "dev-fen-k";
  k.textContent = label;

  const val = document.createElement("code");
  val.className = "dev-fen-val";
  val.textContent = fmtVal(fen);

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "dev-btn-xs";
  btn.textContent = "Copy";
  btn.disabled = !fen;
  btn.addEventListener("click", () => copyTextWithFeedback(btn, fen || ""));

  row.append(k, val, btn);
  return row;
}

function formatDetailValue(val) {
  if (val === null || val === undefined) return "null";
  if (typeof val === "object") return JSON.stringify(val);
  return String(val);
}

function createNotesGroup(title, notes) {
  const group = document.createElement("div");
  group.className = "dev-notes-group";

  const h = document.createElement("div");
  h.className = "dev-subhead";
  h.textContent = `${title} (${notes.length})`;
  group.appendChild(h);

  for (const n of notes) {
    const isTactic = TACTICAL_CATEGORIES.has(n.category);
    const item = document.createElement("div");
    item.className = `dev-note-item ${isTactic ? "is-tactic" : "is-strategy"}`;

    const top = document.createElement("div");
    top.className = "dev-note-top";

    const cat = document.createElement("span");
    cat.className = "dev-note-cat";
    cat.textContent = `[${fmtVal(n.category)}]`;

    const code = document.createElement("code");
    code.className = "dev-note-code";
    code.textContent = fmtVal(n.code);

    const impact = document.createElement("span");
    const impVal = n.impact || "neutral";
    impact.className = `dev-note-impact ${impVal}`;
    impact.textContent = impVal;

    top.append(cat, code, impact);
    item.appendChild(top);

    const entries = n.details && typeof n.details === "object" ? Object.entries(n.details) : [];
    if (entries.length > 0) {
      const detailsWrap = document.createElement("div");
      detailsWrap.className = "dev-note-details";
      for (const [dk, dv] of entries) {
        const chip = document.createElement("span");
        chip.className = "dev-detail-chip";
        chip.textContent = `${dk}=${formatDetailValue(dv)}`;
        detailsWrap.appendChild(chip);
      }
      item.appendChild(detailsWrap);
    }

    group.appendChild(item);
  }

  return group;
}

function buildStartMetadataSection(analysis) {
  const wrap = document.createElement("div");
  wrap.className = "dev-structured";

  const sec = document.createElement("div");
  sec.className = "dev-sec";

  const h = document.createElement("div");
  h.className = "dev-sec-title";
  h.textContent = "Game Metadata (Start Position)";
  sec.appendChild(h);

  const table = document.createElement("div");
  table.className = "dev-table";
  const hdr = analysis.headers || {};
  table.append(
    createScoringRow("schema_version", analysis.schema_version),
    createScoringRow("total_plies", Array.isArray(analysis.plies) ? analysis.plies.length : 0),
    createScoringRow("white", hdr.white),
    createScoringRow("black", hdr.black),
    createScoringRow("white_accuracy", analysis.white_accuracy != null ? `${analysis.white_accuracy}%` : null),
    createScoringRow("black_accuracy", analysis.black_accuracy != null ? `${analysis.black_accuracy}%` : null),
    createScoringRow("result", hdr.result),
    createScoringRow("eco", hdr.eco),
  );
  if (devClientEvals && devClientEvals[0]) {
    const pv = Array.isArray(devClientEvals[0].best_pv) ? devClientEvals[0].best_pv.slice(0, 4).join(" ") : "";
    table.appendChild(createScoringRow("wasm[0] (start)", `${devClientEvals[0].eval_cp} cp${pv ? ` · ${pv}` : ""}`));
  }
  sec.appendChild(table);
  const startLines = devClientEvals ? createWasmLinesGroup("wasm[0] lines", devClientEvals[0]) : null;
  if (startLines) {
    const linesWrap = document.createElement("div");
    linesWrap.className = "dev-wasm-lines";
    linesWrap.appendChild(startLines);
    sec.appendChild(linesWrap);
  }
  wrap.appendChild(sec);

  const fenSec = document.createElement("div");
  fenSec.className = "dev-sec";
  fenSec.appendChild(createFenRow("initial", analysis.initial_fen));
  wrap.appendChild(fenSec);

  return wrap;
}

function buildComparisonBlock(ply, plyIndex) {
  const sec = document.createElement("div");
  sec.className = "dev-sec";

  const wasmBefore = devClientEvals ? devClientEvals[plyIndex] : null;
  const wasmAfter = devClientEvals ? devClientEvals[plyIndex + 1] : null;
  const hasDiff =
    Boolean(wasmAfter) &&
    ply.eval_after !== null &&
    ply.eval_after !== undefined &&
    wasmAfter.eval_cp !== ply.eval_after;

  const headRow = document.createElement("div");
  headRow.className = "dev-sec-head";

  const title = document.createElement("span");
  title.className = "dev-sec-title";
  title.textContent = "Server vs WASM";
  headRow.appendChild(title);

  if (hasDiff) {
    const diffBadge = document.createElement("span");
    diffBadge.className = "dev-diff-badge";
    diffBadge.textContent = "DIFF";
    diffBadge.title = `WASM after (${wasmAfter.eval_cp}) differs from Server eval_after (${ply.eval_after})`;
    headRow.appendChild(diffBadge);
  }
  sec.appendChild(headRow);

  const cmpBox = document.createElement("div");
  cmpBox.className = `dev-cmp${hasDiff ? " has-diff" : ""}`;

  const wasmRow = document.createElement("div");
  wasmRow.className = `dev-cmp-row${!devClientEvals ? " is-muted" : ""}`;
  const wasmTag = document.createElement("span");
  wasmTag.className = "dev-cmp-tag";
  wasmTag.textContent = "WASM";
  const wasmVal = document.createElement("code");
  wasmVal.className = "dev-cmp-val";
  if (!devClientEvals) {
    wasmVal.textContent = "server fallback (not used)";
  } else {
    const bCp = wasmBefore ? wasmBefore.eval_cp : "—";
    const aCp = wasmAfter ? wasmAfter.eval_cp : "—";
    const pv = wasmAfter && Array.isArray(wasmAfter.best_pv) && wasmAfter.best_pv.length > 0
      ? ` · ${wasmAfter.best_pv.slice(0, 4).join(" ")}`
      : "";
    wasmVal.textContent = `${bCp} → ${aCp} cp${pv}`;
  }
  wasmRow.append(wasmTag, wasmVal);

  const srvRow = document.createElement("div");
  srvRow.className = "dev-cmp-row";
  const srvTag = document.createElement("span");
  srvTag.className = "dev-cmp-tag";
  srvTag.textContent = "Server";
  const srvVal = document.createElement("code");
  srvVal.className = "dev-cmp-val";
  const sbCp = ply.eval_before !== undefined && ply.eval_before !== null ? ply.eval_before : "—";
  const saCp = ply.eval_after !== undefined && ply.eval_after !== null ? ply.eval_after : "—";
  const srvPv =
    Array.isArray(ply.best_pv_uci) && ply.best_pv_uci.length > 0
      ? ` · ${ply.best_pv_uci.slice(0, 4).join(" ")}`
      : "";
  srvVal.textContent = `${sbCp} → ${saCp} cp${srvPv}`;
  srvRow.append(srvTag, srvVal);

  cmpBox.append(wasmRow, srvRow);
  sec.appendChild(cmpBox);

  if (devClientEvals) {
    const beforeGroup = createWasmLinesGroup(`before [idx ${plyIndex}]`, wasmBefore);
    const afterGroup = createWasmLinesGroup(`after [idx ${plyIndex + 1}]`, wasmAfter);
    if (beforeGroup || afterGroup) {
      const linesWrap = document.createElement("div");
      linesWrap.className = "dev-wasm-lines";
      if (beforeGroup) linesWrap.appendChild(beforeGroup);
      if (afterGroup) linesWrap.appendChild(afterGroup);
      sec.appendChild(linesWrap);
    }
  }
  return sec;
}

function buildLinesSection(ply) {
  const sec = document.createElement("div");
  sec.className = "dev-sec";

  const hasBestMove = Boolean(ply.best_move);
  const sanPv = Array.isArray(ply.best_pv) ? ply.best_pv : [];
  const uciPv = Array.isArray(ply.best_pv_uci) ? ply.best_pv_uci : [];
  const refMoves = Array.isArray(ply.refuting_moves) ? ply.refuting_moves : [];

  if (!hasBestMove && sanPv.length === 0 && uciPv.length === 0 && refMoves.length === 0) {
    const collapsed = document.createElement("div");
    collapsed.className = "dev-collapsed-line";
    collapsed.textContent = "Lines: none";
    sec.appendChild(collapsed);
    return sec;
  }

  const title = document.createElement("div");
  title.className = "dev-sec-title";
  title.textContent = "Lines";
  sec.appendChild(title);

  const linesWrap = document.createElement("div");
  linesWrap.className = "dev-lines";

  if (hasBestMove) {
    const bm = document.createElement("div");
    bm.className = "dev-line-item";
    const k = document.createElement("span");
    k.className = "dev-line-k";
    k.textContent = "best";
    const v = document.createElement("code");
    v.className = "dev-line-v";
    v.textContent = ply.best_move;
    bm.append(k, v);
    linesWrap.appendChild(bm);
  }

  if (sanPv.length > 0 || uciPv.length > 0) {
    const pvRow = document.createElement("div");
    pvRow.className = "dev-line-item";
    const k = document.createElement("span");
    k.className = "dev-line-k";
    k.textContent = "pv";
    const vWrap = document.createElement("div");
    vWrap.className = "dev-pv-stack";
    if (sanPv.length > 0) {
      const sEl = document.createElement("code");
      sEl.className = "dev-line-v";
      sEl.textContent = sanPv.join(" ");
      vWrap.appendChild(sEl);
    }
    if (uciPv.length > 0) {
      const uEl = document.createElement("code");
      uEl.className = "dev-line-v is-muted";
      uEl.textContent = uciPv.join(" ");
      vWrap.appendChild(uEl);
    }
    pvRow.append(k, vWrap);
    linesWrap.appendChild(pvRow);
  }

  if (refMoves.length > 0) {
    const rm = document.createElement("div");
    rm.className = "dev-line-item";
    const k = document.createElement("span");
    k.className = "dev-line-k";
    k.textContent = "refute";
    const v = document.createElement("code");
    v.className = "dev-line-v";
    v.textContent = refMoves.join(" ");
    rm.append(k, v);
    linesWrap.appendChild(rm);
  }

  sec.appendChild(linesWrap);
  return sec;
}

function buildNotesSection(ply) {
  const sec = document.createElement("div");
  sec.className = "dev-sec";

  const groups = [];
  if (ply.tactics || ply.strategy) {
    const tn = ply.tactics && Array.isArray(ply.tactics.notes) ? ply.tactics.notes : [];
    const tr = ply.tactics && Array.isArray(ply.tactics.refutation_notes) ? ply.tactics.refutation_notes : [];
    const sn = ply.strategy && Array.isArray(ply.strategy.notes) ? ply.strategy.notes : [];
    const sr = ply.strategy && Array.isArray(ply.strategy.refutation_notes) ? ply.strategy.refutation_notes : [];
    if (tn.length) groups.push(["tactics.notes", tn]);
    if (tr.length) groups.push(["tactics.refutation_notes", tr]);
    if (sn.length) groups.push(["strategy.notes", sn]);
    if (sr.length) groups.push(["strategy.refutation_notes", sr]);
  } else {
    const n = Array.isArray(ply.notes) ? ply.notes : [];
    const r = Array.isArray(ply.refutation_notes) ? ply.refutation_notes : [];
    if (n.length) groups.push(["Notes", n]);
    if (r.length) groups.push(["Refutation notes", r]);
  }

  if (groups.length === 0) {
    const collapsed = document.createElement("div");
    collapsed.className = "dev-collapsed-line";
    collapsed.textContent = "Notes (0) · Refutations (0)";
    sec.appendChild(collapsed);
    return sec;
  }

  const title = document.createElement("div");
  title.className = "dev-sec-title";
  title.textContent = "Detector Notes";
  sec.appendChild(title);

  for (const [label, list] of groups) {
    sec.appendChild(createNotesGroup(label, list));
  }
  return sec;
}

function buildStructuredTab(analysis, plyIndex) {
  if (plyIndex < 0 || !Array.isArray(analysis.plies) || !analysis.plies[plyIndex]) {
    return buildStartMetadataSection(analysis);
  }

  const ply = analysis.plies[plyIndex];
  const wrap = document.createElement("div");
  wrap.className = "dev-structured";

  const verdictSec = document.createElement("div");
  verdictSec.className = "dev-verdict-strip";

  const verdictTags = document.createElement("div");
  verdictTags.className = "dev-verdict-tags";

  const cls = ply.classification || "normal";
  const clsBadge = document.createElement("span");
  clsBadge.className = `dev-cls-badge ${cls}`;
  clsBadge.textContent = cls;
  verdictTags.appendChild(clsBadge);

  const badges = Array.isArray(ply.badges) ? ply.badges : [];
  for (const b of badges) {
    const tag = document.createElement("span");
    tag.className = `dev-badge-tag badge-${b}`;
    tag.textContent = String(b);
    verdictTags.appendChild(tag);
  }

  if (ply.is_sharp) {
    const sharpTag = document.createElement("span");
    sharpTag.className = "dev-sharp-pill is-sharp";
    sharpTag.textContent = "sharp";
    verdictTags.appendChild(sharpTag);
  }

  verdictSec.appendChild(verdictTags);

  const metrics = document.createElement("div");
  metrics.className = "dev-verdict-metrics";

  const evalEl = document.createElement("span");
  evalEl.className = "dev-verdict-eval";
  evalEl.textContent = fmtVal(ply.eval_text);
  metrics.appendChild(evalEl);

  if (ply.win_percent !== null && ply.win_percent !== undefined) {
    const winEl = document.createElement("span");
    winEl.className = "dev-verdict-sub";
    winEl.textContent = `${ply.win_percent}%`;
    metrics.appendChild(winEl);
  }

  if (ply.clock_text) {
    const clkEl = document.createElement("span");
    clkEl.className = "dev-verdict-sub";
    clkEl.textContent = ply.clock_text;
    metrics.appendChild(clkEl);
  }

  verdictSec.appendChild(metrics);
  wrap.appendChild(verdictSec);

  const scoreSec = document.createElement("div");
  scoreSec.className = "dev-sec";
  const scoreTable = document.createElement("div");
  scoreTable.className = "dev-table";
  const eb = ply.eval_before !== undefined && ply.eval_before !== null ? ply.eval_before : "—";
  const ea = ply.eval_after !== undefined && ply.eval_after !== null ? ply.eval_after : "—";
  const pvGapText = typeof ply.pv_gap_win === "number" ? `${ply.pv_gap_win.toFixed(1)}%` : "—";
  const secondEvalText =
    typeof ply.second_eval_before === "number"
      ? `${formatCpEval(ply.second_eval_before)} (${ply.second_eval_before} cp)`
      : "—";
  scoreTable.append(
    createScoringRow("cp_loss", ply.cp_loss, true),
    createScoringRow("win_loss", ply.win_loss, true),
    createScoringRow("practical_loss", ply.practical_loss, true),
    createScoringRow("refutation_prob", ply.refutation_prob, true),
    createSharpRow(Boolean(ply.is_sharp)),
    createScoringRow("pv_gap_win", pvGapText, Boolean(ply.is_sharp)),
    createScoringRow("second_eval_before", secondEvalText, false),
    createScoringRow("opponent_elo", ply.opponent_elo, false),
    createScoringRow("eval_before → after", `${eb} → ${ea} cp`, false),
  );
  scoreSec.appendChild(scoreTable);
  wrap.appendChild(scoreSec);

  wrap.appendChild(buildComparisonBlock(ply, plyIndex));
  wrap.appendChild(buildLinesSection(ply));
  wrap.appendChild(buildNotesSection(ply));

  const posSec = document.createElement("div");
  posSec.className = "dev-sec";

  const posSummary = document.createElement("div");
  posSummary.className = "dev-pos-summary";
  const sideChar = ply.is_white ? "W" : "B";
  const parts = [
    `ply ${fmtVal(ply.ply_number)}`,
    `move ${fmtVal(ply.move_number)}`,
    sideChar,
    fmtVal(ply.piece),
    fmtVal(ply.uci),
  ];
  if (ply.clock_text) parts.push(ply.clock_text);
  posSummary.textContent = parts.join(" · ");
  posSec.appendChild(posSummary);

  posSec.appendChild(createFenRow("after", ply.fen_after));
  posSec.appendChild(createFenRow("before", ply.fen_before));

  if (ply.comment) {
    const cRow = document.createElement("div");
    cRow.className = "dev-comment-raw";
    cRow.textContent = `comment: ${ply.comment}`;
    posSec.appendChild(cRow);
  }

  wrap.appendChild(posSec);
  return wrap;
}

function buildRawJsonTab(analysis, plyIndex) {
  const pre = document.createElement("pre");
  pre.className = "dev-raw-pre";
  const code = document.createElement("code");

  let payload;
  if (plyIndex < 0 || !Array.isArray(analysis.plies) || !analysis.plies[plyIndex]) {
    payload = {
      schema_version: analysis.schema_version ?? null,
      headers: analysis.headers ?? null,
      initial_fen: analysis.initial_fen ?? null,
      white_accuracy: analysis.white_accuracy ?? null,
      black_accuracy: analysis.black_accuracy ?? null,
      total_plies: Array.isArray(analysis.plies) ? analysis.plies.length : 0,
      ...(devClientEvals ? { client_eval_start: devClientEvals[0] ?? null } : {}),
    };
  } else {
    payload = analysis.plies[plyIndex];
  }

  code.textContent = JSON.stringify(payload, null, 2);
  pre.appendChild(code);
  return pre;
}

export function renderDevPanel(analysis, plyIndex) {
  lastAnalysis = analysis || null;
  lastPlyIndex = typeof plyIndex === "number" ? plyIndex : -1;

  const panel = elRef("dev-panel");
  if (!panel) return;

  panel.replaceChildren();

  if (!analysis) {
    const body = document.createElement("div");
    body.className = "dev-body";
    const empty = document.createElement("div");
    empty.className = "dev-collapsed-line";
    empty.textContent = "Run analysis to inspect ply data.";
    body.appendChild(empty);
    panel.appendChild(body);
    return;
  }

  const ply =
    plyIndex >= 0 && Array.isArray(analysis.plies) ? analysis.plies[plyIndex] || null : null;

  const head = document.createElement("div");
  head.className = "dev-head";

  const row1 = document.createElement("div");
  row1.className = "dev-head-row";

  const titleGroup = document.createElement("div");
  titleGroup.className = "dev-head-title";

  const schemaPill = document.createElement("span");
  schemaPill.className = "dev-pill";
  schemaPill.textContent = analysis.schema_version ? `v${analysis.schema_version}` : "—";

  const plyLabel = document.createElement("span");
  plyLabel.className = "dev-ply-label";
  if (ply) {
    const movePrefix = ply.is_white ? `${ply.move_number}.` : `${ply.move_number}...`;
    plyLabel.textContent = `ply ${ply.ply_number} · ${movePrefix} ${ply.san} (${ply.uci})`;
  } else {
    plyLabel.textContent = "start position";
  }

  titleGroup.append(schemaPill, plyLabel);

  const nextNoteBtn = document.createElement("button");
  nextNoteBtn.type = "button";
  nextNoteBtn.className = "dev-btn";
  nextNoteBtn.textContent = "Next note →";
  nextNoteBtn.addEventListener("click", () => {
    if (typeof onJumpNextNoteCb === "function") onJumpNextNoteCb();
  });

  row1.append(titleGroup, nextNoteBtn);

  const row2 = document.createElement("div");
  row2.className = "dev-head-row";

  const tabs = document.createElement("div");
  tabs.className = "dev-tabs";
  for (const [id, label] of [
    ["structured", "Structured"],
    ["raw", "Raw JSON"],
  ]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = activeTab === id ? "dev-tab active" : "dev-tab";
    btn.textContent = label;
    btn.addEventListener("click", () => {
      activeTab = id;
      renderDevPanel(lastAnalysis, lastPlyIndex);
    });
    tabs.appendChild(btn);
  }

  const actions = document.createElement("div");
  actions.className = "dev-actions";

  const copyPlyBtn = document.createElement("button");
  copyPlyBtn.type = "button";
  copyPlyBtn.className = "dev-btn";
  copyPlyBtn.textContent = "Copy ply";
  copyPlyBtn.disabled = !ply;
  copyPlyBtn.addEventListener("click", () => {
    if (ply) copyTextWithFeedback(copyPlyBtn, JSON.stringify(ply, null, 2));
  });

  const copyGameBtn = document.createElement("button");
  copyGameBtn.type = "button";
  copyGameBtn.className = "dev-btn";
  copyGameBtn.textContent = "Copy game";
  copyGameBtn.addEventListener("click", () => {
    copyTextWithFeedback(copyGameBtn, JSON.stringify(analysis, null, 2));
  });

  const dlBtn = document.createElement("button");
  dlBtn.type = "button";
  dlBtn.className = "dev-btn";
  dlBtn.textContent = ".json";
  dlBtn.title = "Download full analysis JSON";
  dlBtn.addEventListener("click", () => downloadJson("reassess-analysis.json", analysis));

  actions.append(copyPlyBtn, copyGameBtn, dlBtn);
  row2.append(tabs, actions);

  const legend = document.createElement("div");
  legend.className = "dev-legend";
  for (const [cls, label] of [
    ["tactics", "tactics"],
    ["strategy", "strategy"],
    ["refutation", "refutation"],
    ["sharp", "sharp"],
  ]) {
    const item = document.createElement("span");
    item.className = "dev-legend-item";
    const dot = document.createElement("i");
    dot.className = `dev-dot ${cls}`;
    item.append(dot, document.createTextNode(label));
    legend.appendChild(item);
  }

  head.append(row1, row2, legend);

  const body = document.createElement("div");
  body.className = "dev-body";
  body.appendChild(
    activeTab === "raw"
      ? buildRawJsonTab(analysis, plyIndex)
      : buildStructuredTab(analysis, plyIndex),
  );

  panel.append(head, body);
}
