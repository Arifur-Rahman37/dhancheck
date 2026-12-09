import { useCallback, useEffect, useRef, useState } from "react";
import Home from "./screens/Home";
import Capture from "./screens/Capture";
import Scanning from "./screens/Scanning";
import Result, { ErrorView } from "./screens/Result";
import History from "./screens/History";
import { Account, Forgot, Login, Register, Reset } from "./screens/Auth";
import Assistant from "./screens/Assistant";
import { Experts, MyBookings, OfficerSlots, Pay, SavedResults } from "./screens/Experts";
import { OfficerApply, OfficerPortal } from "./screens/Officer";
import Area from "./screens/Area";
import Admin from "./screens/Admin";
import Legal from "./screens/Legal";
import About from "./screens/About";
import Call from "./screens/Call";
import Button from "./ui/Button";
import Icon from "./ui/Icons";
import Logo from "./ui/Logo";
import { Notice, Page, Spinner } from "./ui/kit";
import { ApiError, predict } from "./api";
import { useAuth } from "./auth";
import { useConfig } from "./config";
import { addHistory, clearHistory, insights, loadHistory, plotsOf, tagHistory } from "./history";
import { prepareImage } from "./image";
import { checkOnDevice, getMode, installedManifest } from "./offline/pack";
import { DISEASE_NAMES, useLang } from "./i18n";
import { Link, navigate, useRoute } from "./router";
import { NEEDS } from "./roles";

function useTheme() {
  const [theme, setTheme] = useState(() => {
    try { const s = localStorage.getItem("dhancheck.theme"); if (s) return s; } catch { /* ignore */ }
    return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("dhancheck.theme", theme); } catch { /* ignore */ }
  }, [theme]);
  return [theme, () => setTheme((x) => (x === "dark" ? "light" : "dark"))];
}

/** Menu entries for a role (guests get login/register). Everything else is reachable from the page itself. */
export function menuItems(role, t) {
  const common = [["/assistant", t.navAssistant], ["/experts", t.navExperts]];
  const by = {
    farmer: [["/bookings", t.navBookings], ["/saved", t.navSaved], ["/account", t.navAccount]],
    officer: [["/officer", t.navOfficer], ["/account", t.navAccount]],
    upazila: [["/area", t.navArea], ["/account", t.navAccount]],
    admin: [["/admin", t.navAdmin], ["/area", t.navArea], ["/account", t.navAccount]],
  };
  const guest = [["/login", t.navLogin], ["/register", t.navRegister], ["/officer-apply", t.navApply]];
  return [...common, ...(role ? by[role] : guest)];
}

function MenuSheet({ open, onClose, role, user, onLogout }) {
  const { t } = useLang();
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    ref.current?.focus();
    return () => window.removeEventListener("keydown", k);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label={t.menuTitle}>
      <button className="absolute inset-0 bg-ink/50" aria-label={t.menuClose} onClick={onClose} tabIndex={-1} />
      <div className="absolute right-0 top-0 flex h-full w-[min(20rem,88vw)] flex-col overflow-y-auto bg-bg p-5 shadow-2xl">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>{user ? <><p className="text-sm text-muted">{t.menuSignedInAs}</p><p className="font-bold">{user.name}</p><p className="text-sm text-muted">{t[`role_${user.role}`]}</p></> : <p className="font-display text-xl font-extrabold">{t.menuTitle}</p>}</div>
          <button ref={ref} onClick={onClose} className="grid h-11 w-11 place-items-center rounded-xl border border-line bg-surface text-xl" aria-label={t.menuClose}>×</button>
        </div>
        <nav aria-label={t.menuTitle} className="flex flex-col gap-1">
          {menuItems(role, t).map(([to, label]) => <Link key={to} to={to} onClick={onClose} className="flex min-h-[48px] items-center rounded-xl px-3 text-[17px] font-bold hover:bg-surface">{label}</Link>)}
          {user && <button onClick={() => { onClose(); onLogout(); }} className="flex min-h-[48px] items-center rounded-xl px-3 text-left text-[17px] font-bold text-chilli hover:bg-surface">{t.navLogout}</button>}
        </nav>
        <div className="mt-auto flex flex-wrap gap-x-4 gap-y-2 pt-6 text-sm"><Link to="/privacy" onClick={onClose} className="font-semibold text-paddy underline">{t.navPrivacy}</Link><Link to="/terms" onClick={onClose} className="font-semibold text-paddy underline">{t.navTerms}</Link><Link to="/about" onClick={onClose} className="font-semibold text-paddy underline">{t.navAbout}</Link></div>
      </div>
    </div>
  );
}

function Guard({ path, route, children }) {
  const { t } = useLang();
  const { user, ready } = useAuth();
  const need = NEEDS[path];
  useEffect(() => { if (ready && !user && need) navigate(`/login?next=${encodeURIComponent(route.path + (route.query && Object.keys(route.query).length ? `?${new URLSearchParams(route.query)}` : ""))}`, { replace: true }); }, [ready, user, need, route]);
  if (!need) return children;
  if (!ready || !user) return <Page><Spinner /></Page>;
  if (!need.includes(user.role)) return <Page title={t.noAccessTitle}><Notice tone="red">{t.noAccessBody}</Notice></Page>;
  return children;
}

export default function App() {
  const { t, lang, setLang } = useLang();
  const [theme, toggleTheme] = useTheme();
  const { user, role, logout } = useAuth();
  const cfg = useConfig();
  const route = useRoute();
  const [menu, setMenu] = useState(false);
  const [screen, setScreen] = useState("home");
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [phase, setPhase] = useState("idle"); // idle | scanning | result | error
  const [result, setResult] = useState(null);
  const [sent, setSent] = useState(null);            // the resized photo that was sent for checking (kept only to offer "give to research")
  const [errKind, setErrKind] = useState(null);
  const [history, setHistory] = useState(loadHistory);
  const [lastT, setLastT] = useState(null);          // timestamp of the check now on screen, so the diary can name its plot

  const reset = useCallback(() => {
    setFile(null); setPreviewUrl((u) => { if (u) URL.revokeObjectURL(u); return null; });
    setPhase("idle"); setResult(null); setSent(null); setErrKind(null); setLastT(null);
  }, []);
  const go = (s) => {
    if (s === "capture" && (screen !== "capture" || route.path !== "/")) reset();
    setScreen(s);
    if (route.path !== "/") navigate("/");
    window.scrollTo?.(0, 0);
  };
  useEffect(() => { window.scrollTo?.(0, 0); }, [route.path]);

  // Online: the server (with heat-map). No internet, or "always on the phone" chosen: the model kept on the phone, if it is there.
  const runCheck = async (prepared) => {
    const onDevice = async (why) => {
      try { return { ...(await checkOnDevice(prepared)), device_reason: why }; } catch { throw new ApiError("device"); }
    };
    const offline = typeof navigator !== "undefined" && navigator.onLine === false;
    if ((offline || getMode() === "device") && (await installedManifest())) return onDevice(offline ? "offline" : "chosen");
    try {
      return await predict(prepared);
    } catch (e) {
      if (e instanceof ApiError && e.kind === "network" && (await installedManifest())) return onDevice("offline");
      throw e;
    }
  };
  const onFile = (f) => { setFile(f); setPreviewUrl(URL.createObjectURL(f)); };
  const check = async () => {
    setPhase("scanning");
    try {
      const prepared = await prepareImage(file);
      const r = await runCheck(prepared);
      setSent(prepared); setResult(r); setPhase("result");
      const nm = r.label ? DISEASE_NAMES[r.label] : null;
      const list = addHistory({ status: r.status, label: r.label, nameBn: nm?.bn, nameEn: nm?.en, conf: r.confidence });
      setHistory(list); setLastT(list[0].t);
    } catch (e) {
      setErrKind(e instanceof ApiError ? e.kind : "server"); setPhase("error");
    }
  };

  let body;
  const p = route.path;
  if (p === "/" || p === "") {
    if (screen === "home") body = <Home go={go} />;
    else if (screen === "history") body = <History items={history} go={go} onClear={() => { clearHistory(); setHistory([]); }} />;
    else if (phase === "scanning") body = <Scanning previewUrl={previewUrl} />;
    else if (phase === "result") body = <Result result={result} previewUrl={previewUrl} photo={sent} onAgain={reset}
      diary={lastT ? { plots: plotsOf(history), current: history.find((e) => e.t === lastT)?.plot || "", onTag: (name) => setHistory(tagHistory(lastT, name)), open: () => go("history") } : null} />;
    else if (phase === "error") body = <ErrorView kind={errKind} onRetry={() => setPhase("idle")} />;
    else body = <Capture previewUrl={previewUrl} onFile={onFile} onCheck={check} onReset={reset} />;
  } else if (p === "/login") body = <Login next={route.query.next} />;
  else if (p === "/register") body = <Register next={route.query.next} />;
  else if (p === "/forgot") body = <Forgot />;
  else if (p === "/reset") body = <Reset token={route.query.token} />;
  else if (p === "/account") body = <Account />;
  else if (p === "/assistant") body = <Assistant disease={route.query.disease} />;
  else if (p === "/experts") body = <Experts disease={route.query.disease} />;
  else if (p.startsWith("/experts/")) body = <OfficerSlots id={p.split("/")[2]} disease={route.query.disease} />;
  else if (p.startsWith("/pay/")) body = <Pay id={p.split("/")[2]} />;
  else if (p === "/bookings") body = <MyBookings />;
  else if (p.startsWith("/call/")) body = <Call id={p.split("/")[2]} />;
  else if (p === "/saved") body = <SavedResults />;
  else if (p === "/officer-apply") body = <OfficerApply />;
  else if (p === "/officer") body = <OfficerPortal />;
  else if (p === "/area") body = <Area />;
  else if (p === "/admin") body = <Admin />;
  else if (p === "/privacy") body = <Legal kind="privacy" />;
  else if (p === "/terms") body = <Legal kind="terms" />;
  else if (p === "/about") body = <About />;
  else body = <Page title={t.notFoundTitle}><Button onClick={() => navigate("/")}>{t.goHome}</Button></Page>;
  if (p.startsWith("/pay/")) body = <Guard path="/bookings" route={route}>{body}</Guard>;
  else if (p.startsWith("/call/")) body = <Guard path="/call" route={route}>{body}</Guard>;
  else body = <Guard path={p} route={route}>{body}</Guard>;

  const onHome = p === "/" || p === "";
  const due = insights(history).some((i) => i.type === "recheck" || i.type === "recheckUnsure");   // a dot on "History" when a plot is worth another check
  const nav = [["home", "home", t.navHome], ["history", "history", t.navHistory]];
  const topLinks = [["home", t.navHome, () => go("home"), onHome && screen === "home"], ["capture", t.navCheck, () => go("capture"), onHome && screen === "capture"],
    ["assistant", t.navAssistant, () => navigate("/assistant"), p === "/assistant"], ["experts", t.navExperts, () => navigate("/experts"), p.startsWith("/experts")],
    ["history", t.navHistory, () => go("history"), onHome && screen === "history"]];
  return (
    <div className="min-h-screen">
      {cfg.demo_mode && <div role="note" className="bg-sonali/30 px-4 py-1.5 text-center text-sm font-semibold">{t.demoBanner}</div>}
      <header className="sticky top-0 z-20 border-b border-line bg-bg/85 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3">
          <button onClick={() => go("home")} className="flex items-center gap-2.5" aria-label={t.navHome}>
            <Logo size={34} /><span className="font-display text-xl font-extrabold">{t.brand}</span>
          </button>
          <nav aria-label={t.topNavLabel} className="hidden items-center gap-1 lg:flex">
            {topLinks.map(([id, label, fn, active]) => (
              <button key={id} onClick={fn} aria-current={active ? "page" : undefined}
                className={`min-h-[44px] rounded-xl px-4 text-[15px] font-bold ${active ? "bg-sonali/25 text-ink" : "text-muted hover:text-ink"}`}>
                {label}{id === "history" && due && <><span aria-hidden="true" className="ml-1.5 inline-block h-2 w-2 rounded-full bg-chilli align-middle" /><span className="sr-only">{t.dyDue}</span></>}
              </button>
            ))}
          </nav>
          <div className="flex items-center gap-2">
            <button onClick={() => setLang(lang === "bn" ? "en" : "bn")} className="min-h-[44px] rounded-xl border border-line bg-surface px-3.5 text-sm font-bold">{t.langSwitch}</button>
            <button onClick={toggleTheme} aria-label={theme === "dark" ? t.themeLight : t.themeDark} className="grid h-11 w-11 place-items-center rounded-xl border border-line bg-surface">
              <Icon name={theme === "dark" ? "sun" : "moon"} size={20} />
            </button>
            <button onClick={() => setMenu(true)} aria-label={t.navMore} aria-haspopup="dialog" className="grid h-11 w-11 place-items-center rounded-xl border border-line bg-surface">
              <Icon name={user ? "user" : "menu"} size={20} />
            </button>
          </div>
        </div>
      </header>
      <main>{body}</main>
      <footer className="px-5 pb-28 pt-2 text-center text-xs text-muted lg:pb-10">
        <p>{t.footerNote}</p>
        <p className="mt-1"><Link to="/privacy" className="font-semibold underline">{t.navPrivacy}</Link> · <Link to="/terms" className="font-semibold underline">{t.navTerms}</Link> · <Link to="/about" className="font-semibold underline">{t.navAbout}</Link></p>
      </footer>
      <MenuSheet open={menu} onClose={() => setMenu(false)} role={role} user={user} onLogout={() => { logout(); navigate("/"); }} />
      <nav aria-label={t.mainNavLabel} className="lg:hidden fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 backdrop-blur">
        <div className="mx-auto grid max-w-md grid-cols-3 items-end px-4 pb-2 pt-1.5">
          {[nav[0]].map(([id, icon, label]) => <NavBtn key={id} active={onHome && screen === id} icon={icon} label={label} onClick={() => go(id)} />)}
          <button onClick={() => go("capture")} aria-label={t.navCheck} aria-current={onHome && screen === "capture" ? "page" : undefined}
            className="mx-auto -mt-7 grid h-16 w-16 place-items-center rounded-full border-4 border-bg bg-sonali text-[#10302F] shadow-[0_6px_0_0_rgb(var(--ink)/.85)] active:translate-y-[3px] active:shadow-[0_3px_0_0_rgb(var(--ink)/.85)]">
            <Icon name="camera" size={28} />
          </button>
          {[nav[1]].map(([id, icon, label]) => <NavBtn key={id} active={onHome && screen === id} icon={icon} label={label} dot={id === "history" && due ? t.dyDue : ""} onClick={() => go(id)} />)}
        </div>
      </nav>
    </div>
  );
}

function NavBtn({ active, icon, label, dot, onClick }) {
  return (
    <button onClick={onClick} aria-current={active ? "page" : undefined}
      className={`relative flex min-h-[52px] flex-col items-center justify-center gap-0.5 rounded-xl text-xs font-bold ${active ? "text-paddy" : "text-muted"}`}>
      <Icon name={icon} size={24} />{label}
      {dot ? <><span aria-hidden="true" className="absolute right-[28%] top-1.5 h-2.5 w-2.5 rounded-full bg-chilli" /><span className="sr-only">{dot}</span></> : null}
    </button>
  );
}
