import { useState } from "react";
import Button from "../ui/Button";
import { Badge, Card, ErrorNote, Notice, Page, Small, Spinner, TextInput, useAction, useLoad } from "../ui/kit";
import { api } from "../api";
import { useFmt } from "../format";
import { DISEASE_NAMES, useLang } from "../i18n";
import { UpazilaSelect } from "./Auth";

function Applications() {
  const { t, lang } = useLang();
  const l = useLoad(() => api.applications("pending"), []);
  const { error, run } = useAction();
  const act = async (fn) => { const r = await run(fn); if (r) l.reload(); };
  if (l.loading) return <Spinner />;
  return (<><ErrorNote error={error || l.error} />{!l.data?.length ? <p className="text-muted">{t.admNoApps}</p> : (
    <ul className="space-y-3">{l.data.map((a) => (
      <Card as="li" key={a.officer.id}>
        <p className="font-bold">{a.officer.name} <span className="font-normal text-muted">· {a.email}</span></p>
        <p className="text-sm text-muted">{a.officer.upazila}, {a.officer.district} · {a.officer.experience_years}y{a.license_no ? ` · ${a.license_no}` : ""}</p>
        <p className="mt-1.5 flex flex-wrap gap-1.5">{a.officer.specialties.map((d) => <Badge key={d} tone="blue">{DISEASE_NAMES[d]?.[lang] ?? d}</Badge>)}</p>
        {a.officer.bio && <p className="mt-2 text-[15px]">{a.officer.bio}</p>}
        <div className="mt-3 flex gap-2"><Small variant="primary" onClick={() => act(() => api.approve(a.officer.id))}>{t.admApprove}</Small><Small variant="danger" onClick={() => act(() => api.reject(a.officer.id))}>{t.admReject}</Small></div>
      </Card>))}</ul>)}</>);
}

function Revenue() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const r = useLoad(() => api.revenue(), []);
  if (r.loading) return <Spinner />;
  if (r.error) return <ErrorNote error={r.error} />;
  const d = r.data;
  return (<><Notice>{t.admRevSim}</Notice>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">{[[t.admRevPaid, n(d.paid_bookings)], [t.admRevGross, fmt.taka(d.gross_bdt)], [t.admRevComm, fmt.taka(d.commission_bdt)], [t.admRevOff, fmt.taka(d.officers_bdt)], [t.admRevRef, fmt.taka(d.refunded_bdt)]].map(([k, v]) => <Card key={k}><dt className="text-sm text-muted">{k}</dt><dd className="text-xl font-extrabold">{v}</dd></Card>)}</dl>
    {d.by_day?.length > 0 && <Card className="mt-5"><h3 className="font-bold">{t.admByDay}</h3><ul className="mt-2 divide-y divide-line text-[15px]">{d.by_day.map((x) => <li key={x.date} className="flex justify-between py-1.5"><span>{fmt.date(x.date)}</span><span>{n(x.paid)} · {fmt.taka(x.commission_bdt)}</span></li>)}</ul></Card>}</>);
}

function Summary() {
  const { t, n } = useLang();
  const s = useLoad(() => api.adminSummary(), []);
  if (s.loading) return <Spinner />;
  if (s.error) return <ErrorNote error={s.error} />;
  const d = s.data;
  return <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">{[[t.sumFarmers, d.farmers], [t.sumOfficers, d.officers_approved], [t.sumPending, d.officers_pending], [t.sumUpazila, d.upazila_offices], [t.sumSaved, d.saved_results], [t.sumShared, d.shared_reports], [t.sumBookings, d.bookings]].map(([k, v]) => <Card key={k}><dt className="text-sm text-muted">{k}</dt><dd className="text-2xl font-extrabold">{n(v)}</dd></Card>)}</dl>;
}

function UpazilaUser() {
  const { t } = useLang();
  const [f, setF] = useState({ name: "", email: "", password: "", upazila: "" });
  const [ok, setOk] = useState(false);
  const { busy, error, run } = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => { e.preventDefault(); setOk(false); const r = await run(() => api.createUpazilaUser(f)); if (r) setOk(true); };
  return (<form onSubmit={submit} className="max-w-md"><h2 className="mb-3 text-lg font-bold">{t.admUpazilaTitle}</h2><ErrorNote error={error} />{ok && <Notice tone="green">{t.admCreated}</Notice>}
    <TextInput id="un" label={t.fullName} value={f.name} onChange={set("name")} required /><TextInput id="ue" type="email" label={t.email} value={f.email} onChange={set("email")} required />
    <TextInput id="up" type="password" label={t.password} hint={t.pwHint} value={f.password} onChange={set("password")} required /><UpazilaSelect id="uu" value={f.upazila} onChange={(v) => setF({ ...f, upazila: v })} required />
    <Button type="submit" className="w-full" disabled={busy || !f.name || !f.email || !f.password || !f.upazila}>{t.admCreate}</Button></form>);
}

function Model() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const m = useLoad(() => api.model(), []);
  const [files, setFiles] = useState({});
  const [ok, setOk] = useState(false);
  const { busy, error, run } = useAction();
  const submit = async (e) => {
    e.preventDefault(); setOk(false);
    const fd = new FormData();
    fd.append("checkpoint", files.checkpoint);
    if (files.calibration) fd.append("calibration", files.calibration);
    if (files.ood) fd.append("ood", files.ood);
    const r = await run(() => api.uploadModel(fd));
    if (r) { setOk(true); m.reload(); }
  };
  const d = m.data;
  return (<>
    {m.loading ? <Spinner /> : d && <Card><h2 className="text-lg font-bold">{t.modelTitle}</h2>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[15px]"><dt className="text-muted">·</dt><dd><Badge tone={d.loaded ? "green" : "red"}>{d.loaded ? t.modelLoaded : t.modelNotLoaded}</Badge> {d.model_name}</dd>
        <dt className="text-muted">{t.modelClasses}</dt><dd>{(d.classes || []).length}: {(d.classes || []).join(", ")}</dd><dt className="text-muted">{t.modelThreshold}</dt><dd>{d.threshold != null ? n(Number(d.threshold).toFixed(3)) : "—"}</dd>
        <dt className="text-muted">{t.modelFile}</dt><dd>{d.file?.name} · {d.file?.size_bytes ? `${n((d.file.size_bytes / 1048576).toFixed(1))} MB` : ""}{d.file?.modified ? ` · ${fmt.dateTime(d.file.modified)}` : ""}</dd></dl></Card>}
    <form onSubmit={submit} className="mt-6 max-w-lg"><h2 className="mb-2 text-lg font-bold">{t.modelUpload}</h2><Notice>{t.modelWarn}</Notice><ErrorNote error={error} />{ok && <Notice tone="green">{t.modelOk}</Notice>}
      {[["checkpoint", t.modelCkpt, ".pt"], ["calibration", t.modelCalib, ".json"], ["ood", t.modelOod, ".npz"]].map(([k, label, acc]) => (
        <div key={k} className="mb-4"><label htmlFor={`f-${k}`} className="mb-1.5 block text-[15px] font-bold">{label}</label><input id={`f-${k}`} type="file" accept={acc} onChange={(e) => setFiles({ ...files, [k]: e.target.files[0] })} className="block w-full text-[15px]" /></div>))}
      <Button type="submit" className="w-full" disabled={busy || !files.checkpoint}>{t.modelGo}</Button></form></>);
}

export default function Admin() {
  const { t } = useLang();
  const [tab, setTab] = useState("apps");
  const tabs = [["apps", t.tabApps, Applications], ["revenue", t.tabRevenue, Revenue], ["summary", t.tabSummary, Summary], ["upazila", t.tabUpazila, UpazilaUser], ["model", t.tabModel, Model]];
  const Body = tabs.find((x) => x[0] === tab)[2];
  return (
    <Page title={t.admTitle} wide>
      <div role="tablist" className="mb-6 flex flex-wrap gap-2">{tabs.map(([k, label]) => <Small key={k} role="tab" aria-selected={tab === k} variant={tab === k ? "primary" : "secondary"} onClick={() => setTab(k)}>{label}</Small>)}</div>
      <Body />
    </Page>
  );
}
