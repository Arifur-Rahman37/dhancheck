import Button from "../ui/Button";
import Icon from "../ui/Icons";
import LinkButton from "../ui/LinkButton";
import { useLang } from "../i18n";
import { insights, plotsOf } from "../history";

/** One plain sentence per insight. Counting only: no severity, no trend, no advice beyond "talk to an officer". */
export function insightText(i, t, lang) {
  const name = (lang === "bn" ? i.nameBn : i.nameEn) || "";
  const key = { repeat: "dyRepeat", recheck: "dyRecheck", recheckUnsure: "dyRecheckUnsure", healthy: "dyHealthy" }[i.type];
  return t[key].replace("{plot}", i.plot).replace("{name}", name).replace("{n}", i.count ?? "").replace("{d}", i.days ?? "");
}

export default function History({ items, onClear, go }) {
  const { t, lang, n } = useLang();
  const when = (ts) => new Date(ts).toLocaleString(lang === "bn" ? "bn-BD" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const title = (it) => it.status === "ok" ? (lang === "bn" ? it.nameBn : it.nameEn) : t[`status_${it.status}`];
  const plots = plotsOf(items);
  const notes = insights(items);
  const groups = plots.length
    ? [...plots.map((p) => [p, items.filter((e) => e.plot === p)]), ...(items.some((e) => !e.plot) ? [[null, items.filter((e) => !e.plot)]] : [])]
    : [[null, items]];
  const num = (txt) => (lang === "bn" ? txt.replace(/\d/g, (d) => "০১২৩৪৫৬৭৮৯"[d]) : txt);
  const row = (it) => (
    <li key={it.t} className="flex items-center justify-between gap-4 px-5 py-4">
      <div>
        <p className="text-lg font-bold">{title(it)}</p>
        <p className="text-sm text-muted">{when(it.t)}</p>
      </div>
      {it.status === "ok" && <span className="rounded-full bg-sonali/25 px-3 py-1 text-sm font-bold">{n(Math.round(it.conf * 100))}%</span>}
    </li>
  );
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
          {notes.length > 0 && (
            <div className="mt-6 rounded-2xl border-[1.5px] border-sonali/60 bg-sonali/15 p-4" role="region" aria-label={t.dyInsights}>
              <h2 className="text-lg font-bold">{t.dyInsights}</h2>
              <ul className="mt-2 space-y-2.5">
                {notes.map((i, k) => (
                  <li key={`${i.type}-${i.plot}-${i.label || ""}-${k}`} className="flex gap-2.5 text-[15px] leading-snug">
                    <Icon name={i.type === "healthy" ? "leaf" : "alert"} size={20} className="mt-0.5 shrink-0 text-paddy" /><span>{num(insightText(i, t, lang))}</span>
                  </li>
                ))}
              </ul>
              {notes.some((i) => i.type !== "healthy") && <LinkButton to="/experts" icon="users" className="mt-3 !min-h-[44px] !text-base">{t.dyTalk}</LinkButton>}
              <p className="mt-3 text-sm text-muted">{t.dyNote}</p>
            </div>
          )}
          {groups.map(([plot, rows]) => (
            <div key={plot ?? "_none"} className="mt-6">
              {plots.length > 0 && <h2 className="mb-2 text-lg font-bold">{plot ?? t.dyNoPlot}</h2>}
              <ul className="divide-y divide-line overflow-hidden rounded-3xl border border-line bg-surface">{rows.map(row)}</ul>
            </div>
          ))}
          <Button variant="ghost" icon="trash" className="mt-4" onClick={onClear}>{t.historyClear}</Button>
        </>
      )}
    </section>
  );
}
