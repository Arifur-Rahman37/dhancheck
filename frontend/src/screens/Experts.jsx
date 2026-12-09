import { MyContributions } from "./Contribute";
import { useEffect, useMemo, useState } from "react";
import Button from "../ui/Button";
import Icon from "../ui/Icons";
import { Badge, Card, ErrorNote, Notice, Page, SelectInput, Small, Spinner, TextInput, useAction, useLoad } from "../ui/kit";
import { api } from "../api";
import { useAuth } from "../auth";
import { DISEASES, useConfig } from "../config";
import { useFmt, fmtVars } from "../format";
import { DISEASE_NAMES, useLang } from "../i18n";
import { Link, navigate } from "../router";
import { UpazilaSelect } from "./Auth";

function OfficerCard({ o, extra, onOpen }) {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  return (
    <Card as="article">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-lg font-bold">{o.name}</h3>
          <p className="text-sm text-muted">{o.upazila}, {o.district} · {t.expYears.replace("{n}", n(o.experience_years))}</p>
        </div>
        <div className="text-right"><p className="text-lg font-extrabold">{fmt.taka(o.fee_bdt)}</p><p className="text-xs text-muted">{t.perSession}</p></div>
      </div>
      {o.bio && <p className="mt-2 text-[15px] leading-snug">{o.bio}</p>}
      <p className="mt-2 flex flex-wrap gap-1.5">{o.specialties.map((d) => <Badge key={d} tone="blue">{DISEASE_NAMES[d]?.[lang] ?? d}</Badge>)}{o.languages.map((l) => <Badge key={l}>{l === "bn" ? t.langBn : t.langEn}</Badge>)}{o.is_demo && <Badge tone="amber">demo</Badge>}</p>
      {extra}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-muted">{o.next_slot ? `${t.expNext}: ${fmt.dateTime(o.next_slot)}` : t.expNoSlots}</span>
        <Small variant="primary" onClick={() => onOpen(o.id)} disabled={!o.free_slots}>{t.expSeeTimes} ({t.expFree.replace("{n}", n(o.free_slots))})</Small>
      </div>
    </Card>
  );
}

export function Experts({ disease: d0 }) {
  const { t, lang, n } = useLang();
  const cfg = useConfig();
  const [f, setF] = useState({ disease: d0 || "", language: "", upazila: "" });
  const [view, setView] = useState(d0 ? "match" : "all");
  useEffect(() => { if (d0) { setF((x) => ({ ...x, disease: d0 })); setView("match"); } }, [d0]);
  const filt = { disease: f.disease, language: f.language, upazila: f.upazila };
  const list = useLoad(() => (view === "match" ? api.officerMatch({ ...filt, language: f.language || lang }) : api.officers(filt)), [view, f.disease, f.language, f.upazila, lang]);
  const open = (id) => navigate(`/experts/${id}${f.disease ? `?disease=${f.disease}` : ""}`);
  return (
    <Page title={t.expTitle} sub={t.expSub} wide>
      <Card className="mb-5">
        <div className="grid gap-x-4 sm:grid-cols-3">
          <SelectInput id="fd" label={t.expDiseaseFilter} value={f.disease} onChange={(e) => setF({ ...f, disease: e.target.value })}>
            <option value="">{t.any}</option>{DISEASES.map((d) => <option key={d} value={d}>{DISEASE_NAMES[d]?.[lang] ?? d}</option>)}
          </SelectInput>
          <SelectInput id="fl" label={t.expLangFilter} value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}>
            <option value="">{t.any}</option><option value="bn">{t.langBn}</option><option value="en">{t.langEn}</option>
          </SelectInput>
          <UpazilaSelect id="fu" value={f.upazila} onChange={(v) => setF({ ...f, upazila: v })} />
        </div>
        <div className="flex gap-2" role="tablist">
          {[["match", t.expBest], ["all", t.expAll]].map(([k, label]) => <Small key={k} role="tab" aria-selected={view === k} variant={view === k ? "primary" : "secondary"} onClick={() => setView(k)}>{label}</Small>)}
        </div>
      </Card>
      <ErrorNote error={list.error} />
      {list.loading ? <Spinner /> : !list.data?.length ? <p className="py-8 text-center text-muted">{t.expNone}</p> : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.data.map((row) => {
            const o = row.officer || row;
            return (
              <OfficerCard key={o.id} o={o} onOpen={open} extra={row.reasons && (
                <div className="mt-3 rounded-xl bg-sprout/15 p-3 text-sm">
                  <p className="font-bold">{t.expMatchScore.replace("{n}", n(Math.round(row.score)))}</p>
                  <ul className="mt-1 list-disc pl-5">{row.reasons.map((r) => <li key={r.code}>{r[lang] || t[`reason_${r.code}`]}</li>)}</ul>
                </div>
              )} />
            );
          })}
        </div>
      )}
    </Page>
  );
}

export function OfficerSlots({ id, disease }) {
  const { t, lang } = useLang();
  const fmt = useFmt(lang);
  const { user } = useAuth();
  const { hold_minutes } = useConfig();
  const [o, setO] = useState(null);
  const slots = useLoad(() => api.officerSlots(id), [id]);
  useEffect(() => { api.officers().then((l) => setO(l.find((x) => String(x.id) === String(id)) || null)).catch(() => {}); }, [id]);
  const [pick, setPick] = useState(null);
  const [note, setNote] = useState("");
  const [dz, setDz] = useState(disease || "");
  const [share, setShare] = useState(false);
  const { busy, error, run } = useAction();
  const days = useMemo(() => {
    const g = {};
    (slots.data || []).forEach((s) => { (g[fmt.dayKey(s.starts_at)] ||= []).push(s); });
    return Object.entries(g);
  }, [slots.data, fmt]);
  const book = async (e) => {
    e.preventDefault();
    const b = await run(() => api.book({ slot_id: pick.id, case: { disease: dz || null, note: note.trim() || null, share_identity: share } }));
    if (b) navigate(`/pay/${b.id}`);
  };
  return (
    <Page title={o?.name || "…"} sub={o ? `${o.upazila}, ${o.district}` : ""} wide>
      <Link to="/experts" query={{ disease }} className="mb-4 inline-block font-bold text-paddy underline">← {t.back}</Link>
      {o && <div className="mb-5"><OfficerCard o={o} onOpen={() => {}} /></div>}
      <h2 className="mb-3 text-xl font-bold">{t.expPickTime}</h2>
      {slots.loading ? <Spinner /> : !days.length ? <p className="text-muted">{t.expNoSlots}</p> : days.map(([day, list]) => (
        <div key={day} className="mb-4"><p className="mb-2 font-bold">{fmt.day(list[0].starts_at)}</p>
          <div className="flex flex-wrap gap-2">{list.map((s) => <Small key={s.id} variant={pick?.id === s.id ? "primary" : "secondary"} aria-pressed={pick?.id === s.id} onClick={() => setPick(s)}>{fmt.time(s.starts_at)}</Small>)}</div>
        </div>
      ))}
      {pick && (
        <Card className="mt-6">
          <h2 className="mb-3 text-lg font-bold">{t.bookTitle} · {fmt.dateTime(pick.starts_at)}</h2>
          {!user ? <Notice>{t.bookLogin} <Link to="/login" query={{ next: `/experts/${id}` }} className="font-bold text-paddy underline">{t.navLogin}</Link></Notice> : user.role !== "farmer" ? <Notice>{t.e_farmer_only}</Notice> : (
            <form onSubmit={book}>
              <ErrorNote error={error} />
              <SelectInput id="bd" label={t.bookDisease} value={dz} onChange={(e) => setDz(e.target.value)}>
                <option value="">—</option>{DISEASES.map((d) => <option key={d} value={d}>{DISEASE_NAMES[d]?.[lang] ?? d}</option>)}
              </SelectInput>
              <TextInput id="bn" label={`${t.bookNote} ${t.optional}`} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
              <label className="mb-4 flex items-start gap-3 text-[15px]"><input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={share} onChange={(e) => setShare(e.target.checked)} /><span><b>{t.bookShare}</b><span className="mt-1 block text-muted">{t.bookShareHint}</span></span></label>
              <p className="mb-3 text-sm text-muted">{fmtVars(t.bookHold, { m: hold_minutes })}</p>
              <Button type="submit" className="w-full" disabled={busy}>{t.bookGo}</Button>
            </form>
          )}
        </Card>
      )}
    </Page>
  );
}

export function Pay({ id }) {
  const { t, lang } = useLang();
  const fmt = useFmt(lang);
  const b = useLoad(() => api.booking(id), [id]);
  const [method, setMethod] = useState("bkash");
  const [now, setNow] = useState(Date.now());
  const { busy, error, run, setError } = useAction();
  useEffect(() => { const i = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(i); }, []);
  const bk = b.data;
  if (b.loading) return <Page><Spinner /></Page>;
  if (b.error) return <Page title={t.payTitle}><ErrorNote error={b.error} /></Page>;
  const left = bk.hold_expires_at ? Math.max(0, Math.floor((new Date(bk.hold_expires_at).getTime() - now) / 1000)) : 0;
  const mmss = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`;
  const pay = async (outcome) => {
    const r = await run(() => api.pay(bk.payment.id, outcome, method));
    if (r) { b.setData(r); if (r.status !== "confirmed") setError({ kind: "pay_failed", message: t.payFailed }); }
  };
  const confirmed = bk.status === "confirmed";
  const open = bk.status === "pending_payment" || bk.status === "payment_failed";
  return (
    <Page title={t.payTitle}>
      <Notice>{t.paySim}</Notice>
      <Card>
        <p className="font-bold">{bk.officer.name}</p>
        <p className="text-muted">{fmt.dateTime(bk.slot.starts_at)} · {t.minutes.replace("{n}", bk.slot.duration_min)}</p>
        <dl className="mt-3 grid grid-cols-[1fr_auto] gap-y-1 text-[15px]">
          <dt>{t.payAmount}</dt><dd className="font-extrabold">{fmt.taka(bk.amount_bdt)}</dd>
          <dt className="text-muted">{t.payFee}</dt><dd className="text-muted">{fmt.taka(bk.platform_fee_bdt)}</dd>
          <dt className="text-muted">{t.payOfficer}</dt><dd className="text-muted">{fmt.taka(bk.officer_amount_bdt)}</dd>
        </dl>
      </Card>
      {confirmed ? <Notice tone="green" className="mt-5">{t.payDone} <Link to="/bookings" className="font-bold text-paddy underline">{t.navBookings}</Link></Notice>
        : bk.status === "expired" || bk.status === "cancelled" ? <Notice tone="red" className="mt-5">{t.payExpired}</Notice>
        : open && (
          <div className="mt-5">
            <p role="timer" className="mb-3 text-lg font-bold">{t.payLeft}: <span className={left < 60 ? "text-chilli" : ""}>{mmss}</span></p>
            <ErrorNote error={error} />
            <SelectInput id="pm" label={t.payMethod} value={method} onChange={(e) => setMethod(e.target.value)}>{["bkash", "nagad", "card"].map((m) => <option key={m} value={m}>{t[`m_${m}`]}</option>)}</SelectInput>
            <div className="grid gap-3">
              <Button onClick={() => pay("success")} disabled={busy || left === 0}>{t.payOk}</Button>
              <Button variant="secondary" onClick={() => pay("failure")} disabled={busy || left === 0}>{t.payFail}</Button>
            </div>
          </div>
        )}
    </Page>
  );
}

export function MyBookings() {
  const { t, lang } = useLang();
  const fmt = useFmt(lang);
  const l = useLoad(() => api.bookings(), []);
  const { busy, error, run } = useAction();
  const cancel = async (b) => { if (!window.confirm(t.bkConfirmCancel)) return; const r = await run(() => api.cancelBooking(b.id)); if (r) l.reload(); };
  const tone = { confirmed: "green", pending_payment: "amber", cancelled: "gray", expired: "gray", payment_failed: "red" };
  return (
    <Page title={t.bkTitle} wide>
      <ErrorNote error={error || l.error} />
      {l.loading ? <Spinner /> : !l.data?.length ? <p className="text-muted">{t.bkNone}</p> : (
        <div className="grid gap-4 md:grid-cols-2">{l.data.map((b) => (
          <Card key={b.id} as="article">
            <div className="flex items-start justify-between gap-2"><div><p className="font-bold">{b.officer.name}</p><p className="text-sm text-muted">{fmt.dateTime(b.slot.starts_at)}</p></div><Badge tone={tone[b.status]}>{t[`s_${b.status}`]}</Badge></div>
            <p className="mt-2 text-sm text-muted">{fmt.taka(b.amount_bdt)}{b.payment.status === "refunded" ? ` · ${t.p_refunded}` : ""}{b.case?.disease ? ` · ${DISEASE_NAMES[b.case.disease]?.[lang] ?? b.case.disease}` : ""}</p>
            <div className="mt-3 flex gap-2">
              {(b.status === "pending_payment" || b.status === "payment_failed") && <Link to={`/pay/${b.id}`} className="inline-flex min-h-[44px] items-center rounded-xl bg-sonali px-4 text-[15px] font-bold text-[#10302F]">{t.bkPayNow}</Link>}
              {b.status === "confirmed" && <Link to={`/call/${b.id}`} className="inline-flex min-h-[44px] items-center gap-2 rounded-xl bg-paddy px-4 text-[15px] font-bold text-white"><Icon name="mic" size={18} />{t.clCall}</Link>}
              {(b.status === "pending_payment" || b.status === "confirmed") && <Small variant="danger" disabled={busy} onClick={() => cancel(b)}>{t.bkCancel}</Small>}
            </div>
            {b.status === "confirmed" && <p className="mt-2 text-sm text-muted">{t.clBookingHint}</p>}
          </Card>))}</div>
      )}
    </Page>
  );
}

export function SavedResults() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const l = useLoad(() => api.results(), []);
  const { error, run } = useAction();
  const [msg, setMsg] = useState("");
  const act = async (fn) => { const r = await run(fn); if (r !== undefined) l.reload(); return r; };
  return (
    <Page title={t.savedTitle} sub={t.savedNote}>
      <ErrorNote error={error || l.error} />
      {msg && <Notice tone="green">{msg}</Notice>}
      {l.loading ? <Spinner /> : !l.data?.length ? <p className="text-muted">{t.savedNone}</p> : (
        <>
          <ul className="space-y-3">{l.data.map((r) => (
            <Card as="li" key={r.id}>
              <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="font-bold">{DISEASE_NAMES[r.disease]?.[lang] ?? r.disease}</p><p className="text-sm text-muted">{fmt.date(r.taken_on)} · {r.upazila}</p></div><Badge tone={r.share_to_area ? "green" : "gray"}>{r.share_to_area ? t.savedShared : t.savedNotShared}</Badge></div>
              <div className="mt-3 flex gap-2"><Small onClick={() => act(() => api.setShare(r.id, !r.share_to_area))}>{r.share_to_area ? t.savedUnshare : t.savedShare}</Small><Small variant="danger" onClick={() => act(async () => { await api.deleteResult(r.id); return true; })}>{t.del}</Small></div>
            </Card>))}</ul>
          <Small className="mt-5" onClick={async () => { const r = await act(() => api.withdrawAll()); if (r) setMsg(t.savedWithdrawn.replace("{n}", n(r.withdrawn))); }}>{t.savedWithdraw}</Small>
        </>
      )}
      <MyContributions />
    </Page>
  );
}
