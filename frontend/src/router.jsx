import { useEffect, useState } from "react";

// Tiny hash router: "#/path/sub?x=1". The browser's own back/forward buttons work, deep links work.
export function parseHash(h = typeof window === "undefined" ? "" : window.location.hash) {
  let s = (h || "").replace(/^#/, "");
  if (!s.startsWith("/")) s = `/${s}`;
  const [p, q = ""] = s.split("?");
  const path = p.replace(/\/+$/, "") || "/";
  const query = {};
  new URLSearchParams(q).forEach((v, k) => { query[k] = v; });
  return { path, query };
}

export function href(path, query) {
  const q = new URLSearchParams();
  Object.entries(query || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") q.set(k, v); });
  const s = q.toString();
  return `#${path}${s ? `?${s}` : ""}`;
}

const notify = () => window.dispatchEvent(new Event("dhan:route"));

export function navigate(to, { replace = false } = {}) {
  const h = to.startsWith("#") ? to : `#${to}`;
  if (window.location.hash !== h) {
    try {
      if (replace) window.history.replaceState(null, "", h); else window.history.pushState(null, "", h);
    } catch { window.location.hash = h; }
  }
  notify();
}

export function useRoute() {
  const [route, setRoute] = useState(() => parseHash());
  useEffect(() => {
    const on = () => setRoute((r) => {
      const n = parseHash();
      return n.path === r.path && JSON.stringify(n.query) === JSON.stringify(r.query) ? r : n;
    });
    on();
    ["hashchange", "popstate", "dhan:route"].forEach((e) => window.addEventListener(e, on));
    return () => ["hashchange", "popstate", "dhan:route"].forEach((e) => window.removeEventListener(e, on));
  }, []);
  return route;
}

/** A real <a href="#/..."> so middle-click and keyboard work; plain clicks go through navigate(). */
export function Link({ to, query, className = "", children, onClick, ...rest }) {
  const h = href(to, query);
  return (
    <a href={h} {...rest} className={className} onClick={(e) => {
      onClick?.(e);
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      e.preventDefault(); navigate(h);
    }}>{children}</a>
  );
}

/** Only same-app paths are accepted as a "go back to" target. */
export const safeNext = (n) => (typeof n === "string" && n.startsWith("/") && !n.startsWith("//") ? n : null);
