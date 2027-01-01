import {START_FEN, BAD_CLASSES, MOVE_CLASS_META, BADGE_META, resolveMoveVisual} from "./config.js";
import {state, el, t} from "./state.js";
import {renderBoard} from "./board.js";
import {createBadgeSvg} from "./badge-icons.js";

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

    if (accuracy !== null && accuracy !== undefined) {
        div.append(document.createTextNode(" — "));

        const acc = document.createElement("span");
        acc.className = "acc";
        acc.textContent = `${accuracy}%`;
        div.appendChild(acc);
    }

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
        return {whiteClock: null, blackClock: null};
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

    return {whiteClock, blackClock};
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
    const {whiteClock, blackClock} = getClocksAtPly(plies, state.plyIndex);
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
    const {primary, badges} = resolveMoveVisual(ply, state.displayMode);
    const hasPrimaryMark = primary && (primary.glyph || primary.key === "book");
    li.className = hasPrimaryMark ? primary.cls : (ply.classification || "");
    li.appendChild(document.createTextNode(ply.san));

    if (primary && primary.glyph) {
        const glyphSpan = document.createElement("span");
        glyphSpan.className = "move-glyph";
        glyphSpan.textContent = primary.glyph;
        li.appendChild(glyphSpan);
    } else if (primary && primary.key === "book") {
        const bookIcon = createBadgeSvg("book", {size: 14, className: "move-badge-svg-sm"});
        if (bookIcon) li.appendChild(bookIcon);
    } else if (badges.length > 0) {
        const dot = document.createElement("span");
        dot.className = `move-badge-dot ${badges[0].cls}`;
        dot.setAttribute("aria-hidden", "true");
        li.appendChild(dot);
    }

    if (index === state.plyIndex) {
        li.classList.add("active");
    }
    if (ply.is_sharp) {
        li.dataset.isSharp = "true";
    }
    li.dataset.index = String(index);
    li.dataset.ply = String(index);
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
    const isError = BAD_CLASSES.has(ply.classification);
    const isCoachMiss =
        state.displayMode === "coach" &&
        isError &&
        Array.isArray(ply.badges) &&
        ply.badges.includes("miss");

    let arrowSpec = null;
    if (isCoachMiss && ply.best_move_uci) {
        arrowSpec = {uci: ply.best_move_uci, kind: "miss"};
    } else if (isError && ply.best_pv_uci && ply.best_pv_uci.length > 0) {
        arrowSpec = {uci: ply.best_pv_uci[0], kind: "refutation"};
    }

    renderBoard(ply.fen_after, ply.uci, animInfo, arrowSpec, ply);
    el.evalText.textContent = ply.eval_text;
    el.evalBar.style.height = `${Math.max(2, Math.min(98, ply.win_percent))}%`;

    el.info.replaceChildren();
    if (ply.classification === "normal") {
        el.info.textContent = t("infoStart");
    } else {
        const {badges} = resolveMoveVisual(ply, state.displayMode);
        const clsMeta = MOVE_CLASS_META[ply.classification];
        const clsLabel = clsMeta ? t(clsMeta.labelKey) : ply.classification;

        const head = document.createElement("div");
        head.className = "info-head";

        const verdict = document.createElement("div");
        verdict.className = `info-verdict ${ply.classification}`;
        verdict.textContent =
            isError && ply.best_move
                ? `${clsLabel} (${ply.best_move})`
                : clsLabel;
        head.appendChild(verdict);

        if (badges.length > 0) {
            const badgesRow = document.createElement("div");
            badgesRow.className = "info-badges";
            for (const b of badges) {
                const chip = document.createElement("span");
                chip.className = `badge-chip ${b.cls}`;
                const icon = createBadgeSvg(b.key, {size: 14, className: "badge-chip-icon"});
                if (icon) chip.appendChild(icon);
                const lbl = document.createElement("span");
                lbl.textContent = t(b.labelKey);
                chip.appendChild(lbl);
                badgesRow.appendChild(chip);
            }
            head.appendChild(badgesRow);
        }

        el.info.appendChild(head);

        if (ply.comment) {
            const body = document.createElement("div");
            body.className = "info-body";
            body.textContent = ply.comment;
            el.info.appendChild(body);
        }
    }

    const activeMove = el.moves.querySelector(`li[data-index="${state.plyIndex}"]`);
    if (activeMove) {
        activeMove.classList.add("active");
        activeMove.scrollIntoView({block: "nearest"});
    }
}

const SUMMARY_ALWAYS_BADGES = ["tactical", "positional", "resource", "miss"];
const SUMMARY_BONUS_BADGES = ["brilliant", "great"];

function computeSideStats(plies, isWhite) {
    let book = 0;
    let inaccuracies = 0;
    let mistakes = 0;
    let blunders = 0;
    let cpLossSum = 0;
    let count = 0;
    const badges = {
        brilliant: 0,
        great: 0,
        tactical: 0,
        positional: 0,
        resource: 0,
        miss: 0,
    };

    for (const p of plies) {
        if (p.is_white !== isWhite) continue;
        count += 1;
        if (p.classification === "book") book += 1;
        else if (p.classification === "inaccuracy") inaccuracies += 1;
        else if (p.classification === "mistake") mistakes += 1;
        else if (p.classification === "blunder") blunders += 1;
        cpLossSum += Math.min(typeof p.cp_loss === "number" ? p.cp_loss : 0, 1000);

        if (Array.isArray(p.badges)) {
            for (const b of p.badges) {
                if (Object.hasOwn(badges, b)) {
                    badges[b] += 1;
                }
            }
        }
    }

    const acpl = count > 0 ? Math.round(cpLossSum / count) : 0;
    return {book, inaccuracies, mistakes, blunders, acpl, badges};
}

function createSummarySide(color, name, accuracy, stats) {
    const card = document.createElement("div");
    card.className = "summary-side";

    const head = document.createElement("div");
    head.className = "summary-head";

    const identity = document.createElement("div");
    identity.className = "summary-identity";

    const dot = document.createElement("span");
    dot.className = `player-dot ${color}`;
    identity.appendChild(dot);

    const nameSpan = document.createElement("span");
    nameSpan.className = "summary-name";
    nameSpan.textContent = name;
    identity.appendChild(nameSpan);

    const headMetrics = document.createElement("div");
    headMetrics.className = "summary-head-metrics";

    const accSpan = document.createElement("span");
    accSpan.className = "summary-acc";
    accSpan.textContent = `${accuracy}%`;

    const acplSpan = document.createElement("span");
    acplSpan.className = "summary-acpl";
    acplSpan.textContent = `${stats.acpl} ${t("summaryAcpl")}`;

    headMetrics.append(accSpan, acplSpan);
    head.append(identity, headMetrics);
    card.appendChild(head);

    const metrics = document.createElement("div");
    metrics.className = "summary-metrics";

    const items = [
        {label: t("summaryBook"), value: stats.book, cls: "book"},
        {label: t("summaryInaccuracies"), value: stats.inaccuracies, cls: "inaccuracy"},
        {label: t("summaryMistakes"), value: stats.mistakes, cls: "mistake"},
        {label: t("summaryBlunders"), value: stats.blunders, cls: "blunder"},
    ];

    for (const item of items) {
        const cell = document.createElement("div");
        cell.className = `summary-stat ${item.cls}`;

        const valEl = document.createElement("span");
        valEl.className = "summary-stat-val";
        valEl.textContent = String(item.value);

        const lblEl = document.createElement("span");
        lblEl.className = "summary-stat-lbl";
        lblEl.textContent = item.label;

        cell.append(valEl, lblEl);
        metrics.appendChild(cell);
    }

    card.appendChild(metrics);

    const totalBadges = Object.values(stats.badges).reduce((sum, n) => sum + n, 0);
    if (state.displayMode === "coach" && totalBadges > 0) {
        const badgeRow = document.createElement("div");
        badgeRow.className = "summary-badges";

        const keys = [
            ...SUMMARY_BONUS_BADGES.filter((k) => stats.badges[k] > 0),
            ...SUMMARY_ALWAYS_BADGES,
        ];

        for (const key of keys) {
            const meta = BADGE_META[key];
            if (!meta) continue;
            const val = stats.badges[key];

            const pill = document.createElement("span");
            pill.className = `summary-badge-pill ${meta.cls}${val === 0 ? " is-zero" : ""}`;

            const icon = createBadgeSvg(key, {size: 14, className: "badge-chip-icon"});
            if (icon) pill.appendChild(icon);

            const lbl = document.createElement("span");
            lbl.textContent = t(meta.labelKey);

            const num = document.createElement("strong");
            num.textContent = String(val);

            pill.append(lbl, num);
            badgeRow.appendChild(pill);
        }

        card.appendChild(badgeRow);
    }

    return card;
}

export function clearGameSummary() {
    if (!el.gameSummary) return;
    el.gameSummary.replaceChildren();
    el.gameSummary.hidden = true;
}

export function renderGameSummary() {
    if (!el.gameSummary) return;
    if (!state.analysis || state.analysis.white_accuracy == null || state.analysis.black_accuracy == null) {
        clearGameSummary();
        return;
    }

    const h = state.analysis.headers;
    const plies = state.analysis.plies;
    const whiteStats = computeSideStats(plies, true);
    const blackStats = computeSideStats(plies, false);

    el.gameSummary.replaceChildren(
        createSummarySide("white", h.white, state.analysis.white_accuracy, whiteStats),
        createSummarySide("black", h.black, state.analysis.black_accuracy, blackStats),
    );
    el.gameSummary.hidden = false;
}
