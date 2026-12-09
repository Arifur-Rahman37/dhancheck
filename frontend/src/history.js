const KEY = "dhancheck.history.v1";
const MAX = 30;

export function loadHistory() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || "[]"); return Array.isArray(v) ? v : []; } catch { return []; }
}
export function addHistory(entry) {
  const list = [{ t: Date.now(), ...entry }, ...loadHistory()].slice(0, MAX);
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* ignore */ }
  return list;
}
export function clearHistory() { try { localStorage.removeItem(KEY); } catch { /* ignore */ } }

/* ---- field diary: the same on-phone history, with an optional plot name on each check ---- */
const DAY = 86400000;
const norm = (s) => String(s || "").trim().replace(/\s+/g, " ").slice(0, 40);

/** Put one check (found by its timestamp) into a plot. An empty name takes it out of the plot. */
export function tagHistory(t, plot) {
  const name = norm(plot);
  const list = loadHistory().map((e) => (e.t === t ? { ...e, plot: name || undefined } : e));
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch { /* ignore */ }
  return list;
}

/** Plot names, most recently used first. */
export function plotsOf(list) {
  const seen = [];
  for (const e of list) if (e.plot && !seen.includes(e.plot)) seen.push(e.plot);
  return seen;
}

/**
 * Plain counting rules, no medical judgement: they use the labels of the checks only, never the confidence (confidence is not severity).
 *  repeat  : the same disease answered 2+ times in one plot within 14 days
 *  recheck : the newest check of a plot named a disease (or said "not sure") 3 to 21 days ago and nothing newer exists
 *  healthy : the newest two checks of a plot were both a healthy leaf
 */
export function insights(list, now = Date.now()) {
  const out = [];
  for (const plot of plotsOf(list)) {
    const rows = list.filter((e) => e.plot === plot && (e.status === "ok" || e.status === "not_sure")).sort((a, b) => b.t - a.t);
    if (!rows.length) continue;
    const last = rows[0];
    const days = Math.floor((now - last.t) / DAY);
    const counts = {};
    for (const e of rows) if (e.status === "ok" && e.label !== "Normal_Leaf" && now - e.t <= 14 * DAY) counts[e.label] = (counts[e.label] || 0) + 1;
    for (const [label, count] of Object.entries(counts)) {
      if (count >= 2) { const e = rows.find((x) => x.label === label); out.push({ type: "repeat", plot, label, nameBn: e.nameBn, nameEn: e.nameEn, count }); }
    }
    if (days >= 3 && days <= 21 && ((last.status === "ok" && last.label !== "Normal_Leaf") || last.status === "not_sure")) {
      out.push({ type: last.status === "ok" ? "recheck" : "recheckUnsure", plot, label: last.label, nameBn: last.nameBn, nameEn: last.nameEn, days });
    }
    if (rows.length >= 2 && rows[0].label === "Normal_Leaf" && rows[1].label === "Normal_Leaf" && rows[0].status === "ok" && rows[1].status === "ok") {
      out.push({ type: "healthy", plot });
    }
  }
  return out;
}
