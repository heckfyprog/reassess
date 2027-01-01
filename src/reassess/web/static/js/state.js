import {I18N} from "./config.js";

export const state = {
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
    displayMode: "coach",
};

export const el = {
    lang: document.getElementById("lang"),
    modeSeg: document.getElementById("mode-seg"),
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
    boardBadges: document.getElementById("board-badges"),
    evalChart: document.getElementById("eval-chart"),
    gameSummary: document.getElementById("game-summary"),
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

export function t(key) {
    const dict = I18N[state.lang] || I18N.en;
    return dict[key] || I18N.en[key] || key;
}
