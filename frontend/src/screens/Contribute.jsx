import { useState } from "react";
import Button from "../ui/Button";
import { Badge, Card, ErrorNote, Notice, Small, Spinner, useAction, useLoad } from "../ui/kit";
import { api } from "../api";
import { useAuth } from "../auth";
import { useFmt } from "../format";
import { DISEASE_NAMES, useLang } from "../i18n";
import { Link } from "../router";

const OFFERED = ["ok", "not_sure", "not_rice_leaf"];

/** On the result screen: a farmer may give THIS photo to research. Nothing is kept unless the box is ticked and the button pressed. */
export function ContributeCard({ photo, status }) {
  const { t } = useLang();
  const { user } = useAuth();
  const [agree, setAgree] = useState(false);
  const [done, setDone] = useState(false);
  const { busy, error, run } = useAction();
  if (!user || user.role !== "farmer" || !photo || !OFFERED.includes(status)) return null;
  const give = async () => { const r = await run(() => api.contribute(photo)); if (r) setDone(true); };
  return (
    <Card as="section" className="mt-6" aria-label={t.conTitle}>
      <h2 className="text-lg font-bold">{t.conTitle}</h2>
      {done ? (
        <p role="status" className="mt-2 font-bold text-paddy">{t.conDone} {t.conWhere} <Link to="/saved" className="underline">{t.navSaved}</Link></p>
      ) : (
        <>
          <p className="mt-2 text-[15px] leading-snug">{t.conBody}</p>
          <label className="mt-3 flex items-start gap-3 text-[15px]">
            <input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span><b>{t.conConsent}</b><span className="mt-1 block text-muted">{t.conConsentNote}</span></span>
          </label>
          {error && <p role="alert" className="mt-2 text-sm font-semibold text-chilli">{t[`e_${error.kind}`] || t.e_server}</p>}
          <Button variant="secondary" className="mt-3 w-full" onClick={give} disabled={busy || !agree}>{t.conGive}</Button>
        </>
      )}
    </Card>
  );
}

const TONE = { pending: "gray", disputed: "amber", final: "green", rejected: "red" };

/** On the "saved" page: the photos this farmer gave, their status, and a way to take them back. */
export function MyContributions() {
  const { t, lang, n } = useLang();
  const fmt = useFmt(lang);
  const l = useLoad(() => api.myContributions(), []);
  const { error, run } = useAction();
  const [msg, setMsg] = useState("");
  const act = async (fn) => { const r = await run(fn); if (r !== undefined) l.reload(); return r; };
  return (
    <section className="mt-10" aria-label={t.conListTitle}>
      <h2 className="text-xl font-bold">{t.conListTitle}</h2>
      <p className="mt-1 text-sm text-muted">{t.conListNote}</p>
      <ErrorNote error={error || l.error} />
      {msg && <Notice tone="green">{msg}</Notice>}
      {l.loading ? <Spinner /> : !l.data?.length ? <p className="mt-3 text-muted">{t.conNone}</p> : (
        <>
          <ul className="mt-3 space-y-3">{l.data.map((c) => (
            <Card as="li" key={c.id}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[15px] text-muted">{fmt.date(c.taken_on)}</p>
                <Badge tone={TONE[c.status]}>{t[`conSt_${c.status}`]}{c.expert_label ? `: ${DISEASE_NAMES[c.expert_label]?.[lang] ?? t[`revLabel_${c.expert_label}`] ?? c.expert_label}` : ""}</Badge>
              </div>
              <Small variant="danger" className="mt-3" onClick={() => act(async () => { await api.withdrawContribution(c.id); return true; })}>{t.del}</Small>
            </Card>))}</ul>
          <Small className="mt-4" onClick={async () => { const r = await act(() => api.withdrawContributions()); if (r) setMsg(t.conWithdrawn.replace("{n}", n(r.withdrawn))); }}>{t.conWithdrawAll}</Small>
        </>
      )}
    </section>
  );
}
