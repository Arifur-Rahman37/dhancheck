import { useState } from "react";
import { Badge, Card, ErrorNote, Notice, Page, SelectInput, Spinner, useLoad } from "../ui/kit";
import { api } from "../api";
import { useAuth } from "../auth";
import { useConfig } from "../config";
import { fmtVars, useFmt } from "../format";
import { DISEASE_NAMES, useLang } from "../i18n";
import { UpazilaSelect } from "./Auth";

const COLORS = { Blast: "#E5A834", Brown_Spot: "#8A5A2B", Bacterial_Leaf_Blight: "#4AA88C", Narrow_Brown_Spot: "#B98A55", Sheath_Blight: "#7BB241", Tungro: "#D6453D" };

export default function Area() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const { role, user } = useAuth();
  const { k_min } = useConfig();
  const [upazila, setUpazila] = useState("");
  const [weeks, setWeeks] = useState(4);
  const q = role === "admin" ? { upazila: upazila || "Savar", weeks } : { weeks };
  const sum = useLoad(() => api.areaSummary(q), [q.upazila, weeks]);
  const ew = useLoad(() => api.earlyWarning(role === "admin" ? { upazila: q.upazila } : {}), [q.upazila]);
  const s = sum.data;
  const fewer = fmtVars(t.areaFewer, { k: n(s?.k_min ?? k_min) });
  const cell = (v, sup) => (sup || v === null || v === undefined ? <span className="text-muted">{fewer}</span> : <b>{n(v)}</b>);
  const visibleMax = Math.max(1, ...(s?.by_disease || []).map((d) => d.count || 0));
  return (
    <Page title={t.areaTitle} sub={s ? `${s.upazila}, ${s.district}` : t.areaSub} wide>
      <p className="-mt-3 mb-5 text-[15px] text-muted">{t.areaSub}</p>
      {(s?.includes_simulated || ew.data?.includes_simulated) && <Notice>{t.areaSim}</Notice>}
      {role === "admin" && <div className="grid gap-x-4 sm:grid-cols-2"><UpazilaSelect id="au" value={upazila} onChange={setUpazila} /></div>}
      <SelectInput id="wk" label={t.areaWeeks} value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>{[2, 4, 8].map((w) => <option key={w} value={w}>{n(w)}</option>)}</SelectInput>
      <ErrorNote error={sum.error || ew.error} />

      <h2 className="mb-3 mt-6 text-xl font-bold">{t.areaWarn}</h2>
      {ew.loading ? <Spinner /> : !ew.data?.flags?.length ? <p className="text-muted">{t.areaNoFlags}</p> : (
        <ul className="space-y-3">{ew.data.flags.map((f) => (
          <Card as="li" key={`${f.disease}-${f.upazila}`} className={f.level === "alert" ? "border-chilli/60" : "border-sonali/70"}>
            <p className="flex flex-wrap items-center gap-2"><Badge tone={f.level === "alert" ? "red" : "amber"}>{t[`lvl_${f.level}`]}</Badge><b>{DISEASE_NAMES[f.disease]?.[lang] ?? f.disease}</b><span className="text-muted">{f.upazila}</span></p>
            <p className="mt-1.5 text-[15.5px]">{lang === "bn" ? f.message_bn : f.message_en}</p>
            <p className="mt-1 text-sm text-muted">{fmtVars(t.areaWeekCount, { n: n(f.week_count) })}</p>
          </Card>))}</ul>
      )}
      {ew.data?.rule && <p className="mt-3 text-sm text-muted"><b>{t.areaRule}:</b> {lang === "bn" ? ew.data.rule.description_bn : ew.data.rule.description_en}</p>}
      <p className="mt-1 text-sm text-muted">{t.areaFlagNote}</p>

      {sum.loading ? <Spinner /> : s && (<>
        <div className="mt-8 grid gap-6 md:grid-cols-2">
          <Card><h2 className="text-lg font-bold">{t.areaByDisease}</h2>
            {s.suppressed ? <p className="mt-2 text-muted">{fmtVars(t.areaHidden, { k: n(s.k_min) })}</p> : (<>
              <p className="mt-1 text-sm text-muted">{t.areaTotal}: {cell(s.total, false)}</p>
              <ul className="mt-3 space-y-3">{s.by_disease.map((d) => (
                <li key={d.disease}><div className="flex justify-between text-[15px]"><span>{DISEASE_NAMES[d.disease]?.[lang] ?? d.disease}</span>{cell(d.count, d.suppressed)}</div>
                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-line"><div className="h-full rounded-full" style={{ width: d.suppressed || d.count == null ? 0 : `${Math.max(3, (d.count / visibleMax) * 100)}%`, background: COLORS[d.disease] || "#1F6F5B" }} /></div></li>))}</ul></>)}
          </Card>
          <Card><h2 className="text-lg font-bold">{t.areaByArea}</h2>
            <ul className="mt-3 divide-y divide-line">{s.by_area.map((a) => <li key={a.upazila} className="flex justify-between py-2 text-[15px]"><span>{a.upazila}</span>{cell(a.total, a.suppressed)}</li>)}</ul></Card>
        </div>
        <Card className="mt-6"><h2 className="text-lg font-bold">{t.areaTimeline}</h2>
          <ul className="mt-3 space-y-2">{s.timeline.map((w) => {
            const vals = Object.entries(w.counts); const shown = vals.filter(([, v]) => v !== null && v !== undefined); const total = shown.reduce((a, [, v]) => a + v, 0);
            const hid = vals.length - shown.length;
            return (<li key={w.week_start} className="grid grid-cols-[5.5rem_1fr_auto] items-center gap-3 text-sm"><span className="text-muted">{fmt.date(w.week_start)}</span>
              <span className="flex h-4 overflow-hidden rounded bg-line/60">{shown.map(([d, v]) => v > 0 && <span key={d} title={`${DISEASE_NAMES[d]?.[lang] ?? d}: ${n(v)}`} style={{ width: `${(v / Math.max(1, ...s.timeline.map((x) => Object.values(x.counts).reduce((a, b) => a + (b || 0), 0)))) * 100}%`, background: COLORS[d] || "#1F6F5B" }} />)}</span>
              <span className="tabular-nums">{shown.length === 0 && hid > 0 ? "–" : <>{n(total)}{hid > 0 ? "+" : ""}</>}</span></li>);
          })}</ul>
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">{Object.keys(COLORS).map((d) => <span key={d}><i className="mr-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[d] }} />{DISEASE_NAMES[d]?.[lang] ?? d}</span>)}</p>
        </Card></>)}
    </Page>
  );
}
