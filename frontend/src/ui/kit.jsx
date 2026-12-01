import { useCallback, useEffect, useRef, useState } from "react";
import { useLang } from "../i18n";
import Icon from "./Icons";

/** Small shared pieces for the platform screens (forms, cards, badges, async loading). */
export const inputCls = "min-h-[48px] w-full rounded-xl border-2 border-line bg-surface px-3.5 text-[17px] text-ink placeholder:text-muted/70 focus:border-paddy";

export function Page({ title, sub, wide, children, actions }) {
  return (
    <section className={`mx-auto px-5 pb-32 pt-8 ${wide ? "max-w-4xl" : "max-w-xl"}`}>
      {title && (
        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div><h1 className="font-display bn-lh text-3xl font-extrabold leading-tight sm:text-4xl">{title}</h1>{sub && <p className="mt-1.5 text-base text-muted">{sub}</p>}</div>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export const Card = ({ children, className = "", as: As = "div", ...p }) => (
  <As {...p} className={`rounded-2xl border-[1.5px] border-line bg-surface p-4 sm:p-5 ${className}`}>{children}</As>
);

export function Field({ label, hint, error, children, id }) {
  return (
    <div className="mb-4">
      <label htmlFor={id} className="mb-1.5 block text-[15px] font-bold">{label}</label>
      {children}
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
      {error && <p className="mt-1 text-sm font-semibold text-chilli">{error}</p>}
    </div>
  );
}
export const TextInput = ({ id, label, hint, error, ...p }) => (
  <Field id={id} label={label} hint={hint} error={error}><input id={id} {...p} className={`${inputCls} ${p.className || ""}`} /></Field>
);
export const SelectInput = ({ id, label, hint, children, ...p }) => (
  <Field id={id} label={label} hint={hint}><select id={id} {...p} className={inputCls}>{children}</select></Field>
);

const TONES = {
  green: "bg-sprout/20 text-paddy", amber: "bg-sonali/30 text-ink", red: "bg-chilli/15 text-chilli", gray: "bg-line text-muted", blue: "bg-paddy/15 text-paddy",
};
export const Badge = ({ tone = "gray", children }) => <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-bold ${TONES[tone]}`}>{children}</span>;

/** Compact action button (the big 52px Button stays for the main action of a screen). */
export function Small({ variant = "secondary", icon, children, className = "", ...p }) {
  const v = { primary: "bg-sonali text-[#10302F] hover:brightness-105", secondary: "border-2 border-line bg-surface hover:border-paddy", danger: "border-2 border-chilli/50 text-chilli hover:bg-chilli/10", ghost: "hover:bg-line/50" }[variant];
  return <button type="button" {...p} className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl px-4 text-[15px] font-bold transition disabled:cursor-not-allowed disabled:opacity-55 ${v} ${className}`}>{icon && <Icon name={icon} size={18} />}{children}</button>;
}

export function ErrorNote({ error }) {
  const { t } = useLang();
  if (!error) return null;
  const text = t[`e_${error.kind}`] || error.message || t.e_server;
  return <p role="alert" className="mb-4 rounded-xl border-2 border-chilli/40 bg-chilli/10 px-4 py-3 text-[15px] font-semibold">{text}</p>;
}
export const Notice = ({ tone = "amber", children, className = "" }) => (
  <div role="status" className={`mb-4 rounded-xl border-[1.5px] px-4 py-3 text-[15px] leading-snug ${tone === "amber" ? "border-sonali/60 bg-sonali/15" : tone === "red" ? "border-chilli/40 bg-chilli/10" : "border-paddy/40 bg-paddy/10"} ${className}`}>{children}</div>
);
export const Spinner = () => { const { t } = useLang(); return <p role="status" className="py-8 text-center text-muted">{t.loading}</p>; };

/** Runs an async loader; returns {data, error, loading, reload, setData}. */
export function useLoad(fn, deps = []) {
  const [st, setSt] = useState({ data: null, error: null, loading: true });
  const alive = useRef(true);
  const run = useCallback(() => {
    setSt((s) => ({ ...s, loading: true, error: null }));
    return Promise.resolve().then(fn).then((data) => { if (alive.current) setSt({ data, error: null, loading: false }); }, (error) => { if (alive.current) setSt({ data: null, error, loading: false }); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { alive.current = true; run(); return () => { alive.current = false; }; }, [run]);
  return { ...st, reload: run, setData: (data) => setSt((s) => ({ ...s, data })) };
}

/** Wraps an async action: busy flag + error state. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (fn) => {
    setBusy(true); setError(null);
    try { return await fn(); } catch (e) { setError(e); return undefined; } finally { setBusy(false); }
  };
  return { busy, error, run, setError };
}
