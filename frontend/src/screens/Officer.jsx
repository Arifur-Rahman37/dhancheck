import { useState } from "react";
import Button from "../ui/Button";
import { Badge, Card, ErrorNote, Notice, Page, Small, Spinner, TextInput, useAction, useLoad } from "../ui/kit";
import { api } from "../api";
import { DISEASES } from "../config";
import { dhakaToIso, useFmt } from "../format";
import { DISEASE_NAMES, useLang } from "../i18n";
import { UpazilaSelect } from "./Auth";

const Checks = ({ legend, options, value, onChange, label }) => (
  <fieldset className="mb-4"><legend className="mb-1.5 text-[15px] font-bold">{legend}</legend>
    <div className="flex flex-wrap gap-2">{options.map((o) => (
      <label key={o} className={`inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-xl border-2 px-3 text-[15px] ${value.includes(o) ? "border-paddy bg-paddy/10 font-bold" : "border-line"}`}>
        <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--paddy))]" checked={value.includes(o)} onChange={() => onChange(value.includes(o) ? value.filter((x) => x !== o) : [...value, o])} />{label(o)}
      </label>))}</div></fieldset>
);

export function OfficerApply() {
  const { t, lang } = useLang();
  const [f, setF] = useState({ name: "", email: "", password: "", upazila: "", languages: ["bn"], specialties: [], experience_years: 1, bio: "", fee_bdt: 300, license_no: "" });
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async (e) => {
    e.preventDefault();
    const r = await run(() => api.applyOfficer({ ...f, experience_years: Number(f.experience_years), fee_bdt: Number(f.fee_bdt), license_no: f.license_no || undefined }));
    if (r) setDone(true);
  };
  if (done) return <Page title={t.applyTitle}><Notice tone="green">{t.applyDone}</Notice></Page>;
  return (
    <Page title={t.applyTitle} sub={t.applySub}>
      <form onSubmit={submit} noValidate>
        <ErrorNote error={error} />
        <TextInput id="an" label={t.fullName} value={f.name} onChange={set("name")} required />
        <TextInput id="ae" type="email" label={t.email} value={f.email} onChange={set("email")} required />
        <TextInput id="ap" type="password" label={t.password} hint={t.pwHint} value={f.password} onChange={set("password")} required autoComplete="new-password" />
        <UpazilaSelect id="au" value={f.upazila} onChange={(v) => setF({ ...f, upazila: v })} required />
        <Checks legend={t.applyLangs} options={["bn", "en"]} value={f.languages} onChange={(v) => setF({ ...f, languages: v })} label={(l) => (l === "bn" ? t.langBn : t.langEn)} />
        <Checks legend={t.applySpec} options={DISEASES} value={f.specialties} onChange={(v) => setF({ ...f, specialties: v })} label={(d) => DISEASE_NAMES[d]?.[lang] ?? d} />
        <TextInput id="ay" type="number" min="0" max="60" label={t.applyYears} value={f.experience_years} onChange={set("experience_years")} />
        <TextInput id="af" type="number" min="0" max="5000" label={t.applyFee} value={f.fee_bdt} onChange={set("fee_bdt")} />
        <TextInput id="ab" label={t.applyBio} value={f.bio} onChange={set("bio")} maxLength={500} />
        <TextInput id="al" label={t.applyLicense} value={f.license_no} onChange={set("license_no")} />
        <Button type="submit" className="w-full" disabled={busy || !f.name || !f.email || !f.password || !f.upazila || !f.languages.length}>{t.applyGo}</Button>
      </form>
    </Page>
  );
}

function SlotsPanel() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const slots = useLoad(() => api.mySlots(), []);
  const [showAll, setShowAll] = useState(false);
  const [date, setDate] = useState("");
  const [time, setTime] = useState("09:00");
  const [days, setDays] = useState(1);
  const { busy, error, run } = useAction();
  const add = async (e) => {
    e.preventDefault();
    const list = Array.from({ length: Number(days) || 1 }, (_, i) => { const d = new Date(`${date}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + i); return dhakaToIso(d.toISOString().slice(0, 10), time); });
    const r = await run(() => api.addSlots(list));
    if (r) slots.reload();
  };
  const tone = { free: "green", held: "amber", booked: "blue" };
  return (
    <Card className="mt-6"><h2 className="text-lg font-bold">{t.offSlots}</h2>
      <form onSubmit={add} className="mt-3 grid items-end gap-3 sm:grid-cols-4">
        <TextInput id="sd" type="date" label={t.offDate} value={date} onChange={(e) => setDate(e.target.value)} required />
        <TextInput id="st" type="time" label={t.offTime} value={time} onChange={(e) => setTime(e.target.value)} required />
        <TextInput id="sr" type="number" min="1" max="14" label={t.offRepeat} value={days} onChange={(e) => setDays(e.target.value)} />
        <div className="mb-4"><Small variant="primary" type="submit" className="w-full" disabled={busy || !date}>{t.offAdd}</Small></div>
      </form>
      <ErrorNote error={error || slots.error} />
      {slots.loading ? <Spinner /> : !slots.data?.length ? <p className="text-muted">{t.offNoSlots}</p> : (
        <><ul className="grid gap-2 sm:grid-cols-2">{(showAll ? slots.data : slots.data.slice(0, 12)).map((s) => (
          <li key={s.id} className="flex items-center justify-between gap-2 rounded-xl border border-line px-3 py-2 text-[15px]"><span>{fmt.dateTime(s.starts_at)}</span>
            <span className="flex items-center gap-2"><Badge tone={tone[s.state]}>{t[`st_${s.state}`]}</Badge>{s.state === "free" && <Small variant="danger" className="min-h-[36px] px-3" aria-label={t.del} onClick={async () => { await run(async () => { await api.removeSlot(s.id); return true; }); slots.reload(); }}>{t.del}</Small>}</span></li>))}</ul>{slots.data.length > 12 && <Small className="mt-3" onClick={() => setShowAll((v) => !v)}>{showAll ? t.offLess : t.offMore.replace("{n}", n(slots.data.length - 12))}</Small>}</>
      )}
    </Card>
  );
}

export function OfficerPortal() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const me = useLoad(() => api.officerMe(), []);
  const approved = me.data?.status === "approved";
  const sessions = useLoad(() => (approved ? api.sessions() : Promise.resolve([])), [approved]);
  const earn = useLoad(() => (approved ? api.earnings() : Promise.resolve(null)), [approved]);
  if (me.loading) return <Page><Spinner /></Page>;
  if (me.error) return <Page title={t.offTitle}><ErrorNote error={me.error} /></Page>;
  const o = me.data.officer;
  return (
    <Page title={t.offTitle} sub={`${o.name} · ${o.upazila}, ${o.district}`} wide>
      {me.data.status === "pending" && <Notice>{t.offPending}</Notice>}
      {me.data.status === "rejected" && <Notice tone="red">{t.offRejected}</Notice>}
      {approved && (<>
        {earn.data && <Card><h2 className="mb-3 text-lg font-bold">{t.offEarn}</h2>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">{[[t.earnSessions, n(earn.data.paid_sessions)], [t.earnUp, n(earn.data.upcoming_sessions)], [t.earnGross, fmt.taka(earn.data.gross_bdt)], [t.earnComm, fmt.taka(earn.data.commission_bdt)], [t.earnNet, fmt.taka(earn.data.net_bdt)]].map(([k, v]) => <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="text-xl font-extrabold">{v}</dd></div>)}</dl></Card>}
        <SlotsPanel />
        <Card className="mt-6"><h2 className="text-lg font-bold">{t.offSessions}</h2><p className="mb-3 text-sm text-muted">{t.offHiddenNote}</p>
          {sessions.loading ? <Spinner /> : !sessions.data?.length ? <p className="text-muted">{t.offNoSessions}</p> : (
            <ul className="space-y-2">{sessions.data.map((s) => (
              <li key={s.booking_id} className="rounded-xl border border-line px-3 py-2 text-[15px]">
                <p className="font-bold">{fmt.dateTime(s.slot.starts_at)} · {s.farmer.display}{s.farmer.identity_shared && s.farmer.email ? ` · ${s.farmer.email}` : ""}</p>
                <p className="text-muted">{t.offCase}: {[s.case.disease && (DISEASE_NAMES[s.case.disease]?.[lang] ?? s.case.disease), s.case.note].filter(Boolean).join(" · ") || "—"}</p>
              </li>))}</ul>)}
        </Card></>)}
    </Page>
  );
}
