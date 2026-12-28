import {t} from "./state.js";

async function postJson(url, payload) {
    const resp = await fetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload),
    });

    const raw = await resp.text();
    let data = null;
    try {
        data = raw ? JSON.parse(raw) : null;
    } catch {
        data = null;
    }

    if (!resp.ok) {
        const detail = data && typeof data.detail === "string" ? data.detail : null;
        throw new Error(detail || `${t("errServer")} (${resp.status})`);
    }

    if (!data) {
        throw new Error(`${t("errServer")} (${resp.status})`);
    }

    return data;
}

export async function postParse(pgn) {
    return postJson("/api/parse", {pgn});
}

export async function postAnalyze(pgn, depth, clientEvals = null) {
    const body = clientEvals !== null ? {pgn, depth, client_evals: clientEvals} : {pgn, depth};
    return postJson("/api/analyze", body);
}
