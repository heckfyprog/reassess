export class BrowserStockfish {
    constructor(workerUrl = "/static/vendor/stockfish/stockfish-19-lite-single.js") {
        this.worker = new Worker(workerUrl);
        this._listener = null;
        this._multiPv = 1;
        this.worker.onmessage = (e) => {
            if (this._listener) this._listener(String(e.data));
        };
    }

    _waitUntil(predicate) {
        return new Promise((resolve) => {
            this._listener = (line) => {
                if (predicate(line)) {
                    this._listener = null;
                    resolve(line);
                }
            };
        });
    }

    async init(hashMb = 32) {
        const ready = this._waitUntil((line) => line === "uciok");
        this.worker.postMessage("uci");
        await ready;

        this.worker.postMessage(`setoption name Hash value ${hashMb}`);
        const isReady = this._waitUntil((line) => line === "readyok");
        this.worker.postMessage("isready");
        await isReady;
    }

    async evaluateFen(fen, depth = 12, multiPv = 1) {
        if (multiPv !== this._multiPv) {
            this.worker.postMessage(`setoption name MultiPV value ${multiPv}`);
            const isReady = this._waitUntil((line) => line === "readyok");
            this.worker.postMessage("isready");
            await isReady;
            this._multiPv = multiPv;
        }
        this.worker.postMessage(`position fen ${fen}`);

        const lines = new Map(); // multipv index -> { multipv, depth, eval_cp, pv }
        const isBlackToMove = fen.split(" ")[1] === "b";

        const done = this._waitUntil((line) => {
            if (line.startsWith("info ") && line.includes(" score ")) {
                const parsed = parseInfoLine(line, isBlackToMove);
                if (parsed) {
                    const prev = lines.get(parsed.multipv);
                    if (!prev || parsed.depth >= prev.depth) {
                        lines.set(parsed.multipv, parsed);
                    }
                }
            }
            return line.startsWith("bestmove ");
        });

        this.worker.postMessage(`go depth ${depth}`);
        await done;

        return Array.from(lines.entries())
            .sort((a, b) => a[0] - b[0])
            .map(([, v]) => ({eval_cp: v.eval_cp, pv: v.pv}));
    }

    terminate() {
        this.worker.terminate();
    }
}

function parseInfoLine(line, isBlackToMove) {
    if (line.includes(" lowerbound ") || line.includes(" upperbound ")) return null;

    const depthMatch = line.match(/\bdepth (\d+)/);
    const mpvMatch = line.match(/\bmultipv (\d+)/);
    const scoreMatch = line.match(/\bscore (cp|mate) (-?\d+)/);
    const pvMatch = line.match(/\bpv (.+)$/);
    if (!scoreMatch) return null;

    let evalCp;
    const val = Number(scoreMatch[2]);
    if (scoreMatch[1] === "cp") {
        evalCp = val;
    } else {
        evalCp = val > 0 ? 10000 - val : -10000 - val;
    }

    if (isBlackToMove) evalCp = -evalCp;
    evalCp = Math.max(-10000, Math.min(10000, Math.round(evalCp)));

    return {
        multipv: mpvMatch ? Number(mpvMatch[1]) : 1,
        depth: depthMatch ? Number(depthMatch[1]) : 0,
        eval_cp: evalCp,
        pv: pvMatch ? pvMatch[1].trim().split(/\s+/).slice(0, 6) : [],
    };
}