import Button from "../ui/Button";
import Icon from "../ui/Icons";
import { useLang } from "../i18n";

export default function History({ items, onClear, go }) {
  const { t, lang, n } = useLang();
  const when = (ts) => new Date(ts).toLocaleString(lang === "bn" ? "bn-BD" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const title = (it) => it.status === "ok" ? (lang === "bn" ? it.nameBn : it.nameEn) : t[`status_${it.status}`];
  return (
    <section className="mx-auto max-w-xl px-5 pb-32 pt-8">
      <h1 className="font-display bn-lh text-3xl font-extrabold">{t.historyTitle}</h1>
      <p className="mt-2 flex items-center gap-2 text-sm text-muted"><Icon name="shield" size={18} />{t.historyNote}</p>
      {items.length === 0 ? (
        <div className="mt-8 rounded-3xl border-2 border-dashed border-line p-8 text-center">
          <p className="text-lg">{t.historyEmpty}</p>
          <Button className="mt-5" icon="camera" onClick={() => go("capture")}>{t.ctaCheck}</Button>
        </div>
      ) : (
        <>
          <ul className="mt-6 divide-y divide-line overflow-hidden rounded-3xl border border-line bg-surface">
            {items.map((it) => (
              <li key={it.t} className="flex items-center justify-between gap-4 px-5 py-4">
                <div>
                  <p className="text-lg font-bold">{title(it)}</p>
                  <p className="text-sm text-muted">{when(it.t)}</p>
                </div>
                {it.status === "ok" && <span className="rounded-full bg-sonali/25 px-3 py-1 text-sm font-bold">{n(Math.round(it.conf * 100))}%</span>}
              </li>
            ))}
          </ul>
          <Button variant="ghost" icon="trash" className="mt-4" onClick={onClear}>{t.historyClear}</Button>
        </>
      )}
    </section>
  );
}
