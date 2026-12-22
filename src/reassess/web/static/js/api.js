import { t } from "./state.js";

export async function postAnalyze(pgn, depth) {
  const resp = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pgn, depth }),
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
