import { useEffect, useState } from "react";
import Button from "../ui/Button";
import { Badge, Card, Notice, Small, useAction } from "../ui/kit";
import SpeakButton from "../ui/SpeakButton";
import { adviceSpeech } from "../voice";
import { SourceList } from "./Assistant";
import { api } from "../api";
import { useAuth } from "../auth";
import { useLang } from "../i18n";
import { Link } from "../router";

/** Advice card: copied passages from the reviewed knowledge base, each with its source (FR6). */
export function AdviceCard({ disease }) {
  const { t, lang } = useLang();
  const [a, setA] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    setA(null); setFailed(false);
    api.advice(disease, lang).then((r) => live && setA(r)).catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [disease, lang]);
  if (failed) return <p className="mt-8 text-sm text-muted">{t.adviceFail}</p>;
  if (!a) return null;
  return (
    <Card as="section" className="mt-8" aria-label={t.adviceTitle}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-bold">{t.adviceTitle}</h2>
        {a.review_status !== "reviewed" && <Badge tone="amber">{t.adviceDraft}</Badge>}
      </div>
      <div className="mt-2"><SpeakButton text={adviceSpeech(a, t)} /></div>
      {a.summary && <p className="mt-3 text-[16px] leading-relaxed">{a.summary}</p>}
      {a.actions?.length > 0 && <><h3 className="mt-4 font-bold">{t.adviceActions}</h3><ul className="mt-1.5 list-disc space-y-1.5 pl-5 text-[15.5px] leading-snug">{a.actions.map((x, i) => <li key={i}>{x.text}</li>)}</ul></>}
      {a.watch_for?.length > 0 && <><h3 className="mt-4 font-bold">{t.adviceWatch}</h3><ul className="mt-1.5 list-disc space-y-1.5 pl-5 text-[15.5px] leading-snug">{a.watch_for.map((x, i) => <li key={i}>{x.text}</li>)}</ul></>}
      {a.see_officer_if?.length > 0 && <><h3 className="mt-4 font-bold">{t.adviceOfficer}</h3><ul className="mt-1.5 list-disc space-y-1.5 pl-5 text-[15.5px] leading-snug">{a.see_officer_if.map((x, i) => <li key={i}>{x}</li>)}</ul></>}
      <SourceList sources={a.sources} />
    </Card>
  );
}

/** Save a result (date + disease + upazila only) and optionally share it anonymously with the upazila office (FR8, FR13). */
export function SaveShare({ disease }) {
  const { t } = useLang();
  const { user } = useAuth();
  const [share, setShare] = useState(!!user?.share_default);
  const [done, setDone] = useState(null);
  const { busy, error, run } = useAction();
  useEffect(() => { setShare(!!user?.share_default); }, [user?.share_default]);
  if (!user) return <Notice className="mt-6">{t.saveNeedLogin} <Link to="/login" query={{ next: "/" }} className="font-bold text-paddy underline">{t.navLogin}</Link></Notice>;
  if (user.role !== "farmer") return null;
  if (!user.upazila) return <Notice className="mt-6">{t.needUpazila}. <Link to="/account" className="font-bold text-paddy underline">{t.goAccount}</Link></Notice>;
  const save = async () => { const r = await run(() => api.saveResult({ disease, share_to_area: share })); if (r) setDone(r); };
  return (
    <Card className="mt-6">
      {done ? (
        <p role="status" className="font-bold text-paddy">{done.share_to_area ? t.saveDoneShared : t.saveDone} <Link to="/saved" className="underline">{t.viewSaved}</Link></p>
      ) : (
        <>
          <label className="flex items-start gap-3 text-[15px]">
            <input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={share} onChange={(e) => setShare(e.target.checked)} />
            <span><b>{t.shareToArea}</b><span className="mt-1 block text-muted">{t.shareExplain}</span></span>
          </label>
          {error && <p role="alert" className="mt-2 text-sm font-semibold text-chilli">{t[`e_${error.kind}`] || t.e_server}</p>}
          <Button variant="secondary" className="mt-3 w-full" onClick={save} disabled={busy}>{t.saveResult}</Button>
        </>
      )}
    </Card>
  );
}
