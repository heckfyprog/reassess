export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export const SAMPLE_PGN = `[Event "Sample Game"]
[White "Player 1"]
[Black "Player 2"]
[WhiteElo "1500"]
[BlackElo "1500"]
[Result "1-0"]

1. e4 { [%clk 0:05:00] } 1... e5 { [%clk 0:05:00] } 2. Nf3 { [%clk 0:04:58] } 2... Nc6 { [%clk 0:04:57] } 3. Bc4 { [%clk 0:04:55] } 3... Bc5 { [%clk 0:04:54] } 4. c3 { [%clk 0:04:52] } 4... Nf6 { [%clk 0:04:50] } 5. d4 { [%clk 0:04:48] } 5... exd4 { [%clk 0:04:45] } 6. cxd4 { [%clk 0:04:46] } 6... Bb4+ { [%clk 0:04:41] } 7. Bd2 { [%clk 0:04:40] } 7... Nxe4 { [%clk 0:04:36] } 8. Bxb4 { [%clk 0:04:38] } 8... Nxb4 { [%clk 0:04:33] } 9. Bxf7+ { [%clk 0:04:35] } 9... Kxf7 { [%clk 0:04:28] } 10. Qb3+ { [%clk 0:04:32] } 10... d5 { [%clk 0:04:22] } 11. Ne5+ { [%clk 0:04:29] } 11... Ke6 { [%clk 0:04:15] } 12. Qxb4 { [%clk 0:04:26] } 1-0`;

export const I18N = {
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
        statusParsing: "Parsing PGN...",
        statusStockfishInit: "Loading Stockfish WASM...",
        statusAnalyzingServer: "Analyzing tactics & strategy...",
        statusAnalyzing: "Analyzing game (Stockfish + Maia + imbalances)...",
        summaryAccuracy: "Accuracy",
        summaryBook: "Book",
        summaryInaccuracies: "Inaccuracies",
        summaryMistakes: "Mistakes",
        summaryBlunders: "Blunders",
        summaryAcpl: "ACPL",
        classBook: "Book",
        classForced: "Forced",
        classGood: "Good",
        classInaccuracy: "Inaccuracy",
        classMistake: "Mistake",
        classBlunder: "Blunder",
        badgeBrilliant: "Brilliant",
        badgeGreat: "Great",
        badgeTactical: "Tactical",
        badgePositional: "Positional",
        badgeResource: "Resource",
        badgeMiss: "Miss",
        errServer: "Server error",
        errFailed: "Failed to run analysis.",
    },
};

export const PIECE_CLASS = {
    K: "wK", Q: "wQ", R: "wR", B: "wB", N: "wN", P: "wP",
    k: "bK", q: "bQ", r: "bR", b: "bB", n: "bN", p: "bP",
};

export const FILES = "abcdefgh";

export const BAD_CLASSES = new Set(["inaccuracy", "mistake", "blunder"]);

export const MOVE_CLASS_META = {
    book: { glyph: "📖", cls: "book", labelKey: "classBook", priority: 10 },
    forced: { glyph: "", cls: "forced", labelKey: "classForced", priority: 0 },
    good: { glyph: "", cls: "good", labelKey: "classGood", priority: 0 },
    inaccuracy: { glyph: "?!", cls: "inaccuracy", labelKey: "classInaccuracy", priority: 20 },
    mistake: { glyph: "?", cls: "mistake", labelKey: "classMistake", priority: 30 },
    blunder: { glyph: "??", cls: "blunder", labelKey: "classBlunder", priority: 40 },
};

export const MOVE_GLYPHS = {
    book: "📖",
    forced: "",
    good: "",
    inaccuracy: "?!",
    mistake: "?",
    blunder: "??",
};

export const BADGE_META = {
    brilliant: { key: "brilliant", glyph: "!!", cls: "badge-brilliant", labelKey: "badgeBrilliant", priority: 70, primary: true },
    great: { key: "great", glyph: "!", cls: "badge-great", labelKey: "badgeGreat", priority: 60, primary: true },
    miss: { key: "miss", glyph: "✕", cls: "badge-miss", labelKey: "badgeMiss", priority: 50, primary: true },
    tactical: { key: "tactical", glyph: "⚡", cls: "badge-tactical", labelKey: "badgeTactical", priority: 30, primary: false },
    positional: { key: "positional", glyph: "◈", cls: "badge-positional", labelKey: "badgePositional", priority: 20, primary: false },
    resource: { key: "resource", glyph: "🛡", cls: "badge-resource", labelKey: "badgeResource", priority: 10, primary: false },
};

export function resolveMoveVisual(ply) {
    if (!ply) {
        return { primary: null, badges: [] };
    }

    const rawBadges = Array.isArray(ply.badges) ? ply.badges : [];
    const seen = new Set();
    const badges = [];
    for (const key of rawBadges) {
        if (seen.has(key)) continue;
        const meta = BADGE_META[key];
        if (!meta) continue;
        seen.add(key);
        badges.push(meta);
    }
    badges.sort((a, b) => b.priority - a.priority);

    const cls = ply.classification || "";
    const clsMeta = MOVE_CLASS_META[cls] || null;

    let primary = null;
    for (const b of badges) {
        if (b.primary) {
            primary = {
                kind: "badge",
                key: b.key,
                glyph: b.glyph,
                cls: b.cls,
                labelKey: b.labelKey,
            };
            break;
        }
    }

    if (!primary && clsMeta && clsMeta.glyph) {
        primary = {
            kind: "classification",
            key: cls,
            glyph: clsMeta.glyph,
            cls: clsMeta.cls,
            labelKey: clsMeta.labelKey,
        };
    }

    return { primary, badges };
}
