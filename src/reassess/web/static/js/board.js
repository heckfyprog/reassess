import {START_FEN, PIECE_CLASS, FILES, BAD_CLASSES, resolveMoveVisual} from "./config.js";
import {state, el, t} from "./state.js";
import {createBadgeSvg} from "./badge-icons.js";

const SQUARE_RE = /^[a-h][1-8]$/;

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

function buildArrowSvg(arrowSpec) {
    if (!state.showArrows || !arrowSpec) return null;
    const uci = typeof arrowSpec === "string" ? arrowSpec : arrowSpec.uci;
    const kind = typeof arrowSpec === "string" ? "refutation" : (arrowSpec.kind || "refutation");
    if (!uci) return null;

    const mv = uciToMove(uci);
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

    const isMiss = kind === "miss";
    const markerId = isMiss ? "miss-head" : "refutation-head";
    const color = isMiss ? "var(--arrow-miss)" : "var(--arrow-refutation)";

    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 800 800");
    svg.setAttribute("class", `arrows arrows--${kind}`);

    const defs = document.createElementNS(ns, "defs");
    const marker = document.createElementNS(ns, "marker");
    marker.setAttribute("id", markerId);
    marker.setAttribute("markerWidth", "4");
    marker.setAttribute("markerHeight", "4");
    marker.setAttribute("refX", "2.4");
    marker.setAttribute("refY", "2");
    marker.setAttribute("orient", "auto");

    const poly = document.createElementNS(ns, "polygon");
    poly.setAttribute("points", "0 0, 4 2, 0 4");
    poly.setAttribute("fill", color);
    marker.appendChild(poly);
    defs.appendChild(marker);
    svg.appendChild(defs);

    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", String(startX));
    line.setAttribute("y1", String(startY));
    line.setAttribute("x2", String(endX));
    line.setAttribute("y2", String(endY));
    line.setAttribute("stroke", color);
    line.setAttribute("stroke-width", "13");
    line.setAttribute("stroke-linecap", "round");
    line.setAttribute("marker-end", `url(#${markerId})`);
    svg.appendChild(line);

    return svg;
}

function collectSquaresFromField(raw, out) {
    if (!raw) return;
    if (Array.isArray(raw)) {
        for (const item of raw) {
            if (typeof item === "string") {
                const sq = item.trim().toLowerCase();
                if (SQUARE_RE.test(sq)) out.push(sq);
            }
        }
    } else if (typeof raw === "string") {
        for (const part of raw.split(/[\s,]+/)) {
            const sq = part.trim().toLowerCase();
            if (SQUARE_RE.test(sq)) out.push(sq);
        }
    }
}

function buildNoteSquaresSvg(ply, lastUci) {
    if (!state.showArrows || state.displayMode !== "coach") return null;
    if (!ply || !Array.isArray(ply.notes) || ply.notes.length === 0) return null;

    const exclude = new Set();
    if (lastUci && lastUci.length >= 4) {
        exclude.add(lastUci.slice(0, 2).toLowerCase());
        exclude.add(lastUci.slice(2, 4).toLowerCase());
    }

    const found = [];
    const seen = new Set();
    for (const note of ply.notes) {
        if (!note || note.impact !== "positive") continue;
        const details = note.details;
        if (!details || typeof details !== "object") continue;

        const candidates = [];
        collectSquaresFromField(details.square, candidates);
        collectSquaresFromField(details.squares, candidates);

        for (const sq of candidates) {
            if (exclude.has(sq) || seen.has(sq)) continue;
            seen.add(sq);
            found.push(sq);
            if (found.length >= 3) break;
        }
        if (found.length >= 3) break;
    }

    if (found.length === 0) return null;

    const badges = Array.isArray(ply.badges) ? ply.badges : [];
    let tint = "positional";
    if (badges.includes("tactical")) tint = "tactical";
    else if (badges.includes("positional")) tint = "positional";
    else if (badges.includes("resource")) tint = "resource";

    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 800 800");
    svg.setAttribute("class", "sq-overlays");

    for (const sq of found) {
        const rc = squareToRC(sq);
        if (!rc) continue;
        const {r: vr, c: vc} = visualRC(rc.row, rc.col);
        const rect = document.createElementNS(ns, "rect");
        rect.setAttribute("x", String(vc * 100 + 6));
        rect.setAttribute("y", String(vr * 100 + 6));
        rect.setAttribute("width", "88");
        rect.setAttribute("height", "88");
        rect.setAttribute("rx", "12");
        rect.setAttribute("class", `sq-overlay-rect ${tint}`);
        svg.appendChild(rect);
    }

    return svg;
}

function humanizeNoteCode(code) {
    if (!code || typeof code !== "string") return "";
    const words = code.replace(/_/g, " ").trim();
    if (!words) return "";
    return words.charAt(0).toUpperCase() + words.slice(1);
}

function buildBadgeTooltip(primary, ply) {
    const label = t(primary.labelKey);
    if (!ply) return label;

    if ((primary.key === "miss" || BAD_CLASSES.has(ply.classification)) && ply.best_move) {
        return `${label} · Best: ${ply.best_move}`;
    }

    if (Array.isArray(ply.notes) && ply.notes.length > 0) {
        const preferred =
            ply.notes.find((n) => n && n.impact === "positive" && n.code) ||
            ply.notes.find((n) => n && n.code);
        if (preferred) {
            const reason = humanizeNoteCode(preferred.code);
            if (reason) return `${label} · ${reason}`;
        }
    }

    return label;
}

function buildMoveBadge(uci, ply, hasAnim) {
    if (!uci || !ply) return null;
    const {primary} = resolveMoveVisual(ply, state.displayMode);
    if (!primary) return null;

    const svg = createBadgeSvg(primary.key, {size: 24, className: "move-badge-svg"});
    if (!svg) return null;

    const mv = uciToMove(uci);
    if (!mv) return null;

    const {r: vr, c: vc} = visualRC(mv.to.row, mv.to.col);
    const xPct = (vc + 1) * 12.5 - 0.5;
    const yPct = vr * 12.5 + 0.5;

    const badge = document.createElement("span");
    badge.className = `move-badge ${primary.cls}`;
    badge.title = buildBadgeTooltip(primary, ply);
    badge.setAttribute("aria-label", badge.title);
    badge.style.left = `${xPct}%`;
    badge.style.top = `${yPct}%`;
    if (hasAnim) {
        badge.style.animationDelay = "110ms";
    }
    badge.appendChild(svg);
    return badge;
}

export function renderBoard(fen, lastUci = null, animInfo = null, arrowSpec = null, ply = null) {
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

    const noteSqSvg = buildNoteSquaresSvg(ply, lastUci);
    if (noteSqSvg) {
        frag.appendChild(noteSqSvg);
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

    const arrowSvg = buildArrowSvg(arrowSpec);
    if (arrowSvg) {
        frag.appendChild(arrowSvg);
    }

    el.board.replaceChildren(frag);

    if (el.boardBadges) {
        const badgeEl = buildMoveBadge(lastUci, ply, animatedPieces.length > 0);
        if (badgeEl) {
            el.boardBadges.replaceChildren(badgeEl);
        } else {
            el.boardBadges.replaceChildren();
        }
    }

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
