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
