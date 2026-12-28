import {START_FEN, PIECE_CLASS, FILES, BAD_CLASSES, MOVE_GLYPHS} from "./config.js";
import {state, el} from "./state.js";

function squareToRC(sq) {
    if (!sq || sq.length < 2) return null;
    const col = FILES.indexOf(sq[0]);
    const row = 8 - Number(sq[1]);
    if (col < 0 || Number.isNaN(row) || row < 0 || row > 7) return null;
    return {row, col};
}

function uciToMove(uci) {
    if (!uci || uci.length < 4) return null;
    const from = squareToRC(uci.slice(0, 2));
    const to = squareToRC(uci.slice(2, 4));
    if (!from || !to) return null;
    return {from, to};
}

function visualRC(row, col) {
    return {
        r: state.flipped ? 7 - row : row,
        c: state.flipped ? 7 - col : col,
    };
}

function squareTransform(row, col) {
    const {r, c} = visualRC(row, col);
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
        const rStart = isForward ? {row: rankRow, col: rookFromCol} : {row: rankRow, col: rookToCol};
        const rEnd = isForward ? {row: rankRow, col: rookToCol} : {row: rankRow, col: rookFromCol};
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
            const {r, c} = visualRC(row, col);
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

function buildMoveBadge(uci, classification, hasAnim) {
  if (!uci || !BAD_CLASSES.has(classification)) return null;
  const glyph = MOVE_GLYPHS[classification];
  if (!glyph) return null;

  const mv = uciToMove(uci);
  if (!mv) return null;

  const { r: vr, c: vc } = visualRC(mv.to.row, mv.to.col);
  const xPct = vc === 7 ? 97.25 : (vc + 1) * 12.5 - 0.4;
  const yPct = vr === 0 ? 2.75 : vr * 12.5 + 0.4;

  const badge = document.createElement("span");
  badge.className = `move-badge ${classification}`;
  badge.textContent = glyph;
  badge.setAttribute("aria-hidden", "true");
  badge.style.left = `${xPct}%`;
  badge.style.top = `${yPct}%`;
  if (hasAnim) {
    badge.style.animationDelay = "110ms";
  }
  return badge;
}

export function renderBoard(fen, lastUci = null, animInfo = null, arrowUci = null, badgeClass = null) {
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

    const badgeEl = buildMoveBadge(lastUci, badgeClass, animatedPieces.length > 0);
    if (badgeEl) {
        frag.appendChild(badgeEl);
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
