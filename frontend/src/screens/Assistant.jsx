import { useEffect, useRef, useState } from "react";
import Button from "../ui/Button";
import { Badge, Card, ErrorNote, Page, Small } from "../ui/kit";
import SpeakButton from "../ui/SpeakButton";
import { api } from "../api";
import { DISEASE_NAMES, useLang } from "../i18n";
import { Link } from "../router";
import { answerSpeech, canListen, canSpeak, useListener, useSpeaker, useVoiceStatus } from "../voice";

export function SourceList({ sources }) {
  const { t } = useLang();
  if (!sources?.length) return null;
  return (
    <div className="mt-3 text-sm">
      <p className="font-bold text-muted">{t.asstSources}</p>
      <ul className="mt-1 space-y-1">
        {sources.map((s) => (
          <li key={s.id}>{s.url ? <a href={s.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-paddy underline">{s.title}</a> : <span className="font-semibold">{s.title}</span>}{s.org ? <span className="text-muted"> · {s.org}</span> : null}</li>
        ))}
      </ul>
    </div>
  );
}

export default function Assistant({ disease }) {
  const { t, lang, n } = useLang();
  const [ctx, setCtx] = useState(disease || "");
  const [q, setQ] = useState("");
  const [msgs, setMsgs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const end = useRef(null);
  const mic = useListener(lang);
  const speaker = useSpeaker(lang);
  const voiceOk = useVoiceStatus(lang) !== "none";
  const [voiceMode, setVoiceMode] = useState(false);      // speak the answer, then listen again
  const voiceRef = useRef(false);
  voiceRef.current = voiceMode;
  const listenRef = useRef(null);
  useEffect(() => { setCtx(disease || ""); }, [disease]);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [msgs, busy]);

  const send = async (text) => {
    const question = (text ?? q).trim();
    if (!question || busy) return;
    setQ(""); setError(null); setBusy(true);
    setMsgs((m) => [...m, { who: "me", text: question }]);
    try {
      const r = await api.ask({ question, lang, ...(ctx ? { disease: ctx } : {}) });
      setMsgs((m) => [...m, { who: "bot", r }]);
      if (voiceRef.current && !speaker.speak(answerSpeech(r, t), { onEnd: () => voiceRef.current && listenRef.current?.() })) setVoiceMode(false);
    } catch (e) { setError(e); setVoiceMode(false); } finally { setBusy(false); }
  };

  const listen = () => { speaker.stop(); return mic.start({ onFinal: (text) => send(text) }); };
  listenRef.current = listen;
  useEffect(() => { if (mic.error) setVoiceMode(false); }, [mic.error]);   // a failed microphone ends the voice conversation
  const toggleVoice = (on) => {
    setVoiceMode(on);
    if (on) listen(); else { mic.stop(); speaker.stop(); }
  };

  return (
    <Page title={t.asstTitle} sub={t.asstSub}>
      {ctx && (
        <p className="mb-4 flex flex-wrap items-center gap-2 text-[15px]">
          <Badge tone="blue">{t.asstContext.replace("{d}", DISEASE_NAMES[ctx]?.[lang] ?? ctx)}</Badge>
          <Small variant="ghost" onClick={() => setCtx("")}>{t.asstClearCtx}</Small>
        </p>
      )}
      <div aria-live="polite" className="space-y-4">
        {msgs.length === 0 && (
          <Card>
            <p className="font-bold">{t.asstTry}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {[t.sug1, t.sug2, t.sug3, t.sug4].map((s) => <Small key={s} onClick={() => send(s)}>{s}</Small>)}
            </div>
          </Card>
        )}
        {msgs.map((m, i) => m.who === "me" ? (
          <div key={i} className="ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-paddy px-4 py-3 text-[16px] text-white"><span className="sr-only">{t.asstYou}: </span>{m.text}</div>
        ) : (
          <Card key={i} className={m.r.answered ? "" : "border-sonali/70 bg-sonali/10"}>
            <span className="sr-only">{t.asstBot}: </span>
            <div className="mb-2"><SpeakButton text={answerSpeech(m.r, t)} /></div>
            {!m.r.answered && m.r.refusal_reason && <p className="mb-2"><Badge tone={m.r.refusal_reason === "emergency_or_out_of_scope" ? "red" : "amber"}>{t[`asstRefuse_${m.r.refusal_reason}`]}</Badge></p>}
            {m.r.answered ? (
              <div className="space-y-2.5 text-[16px] leading-relaxed">{m.r.passages.map((p) => <p key={p.id}>{p.text}</p>)}</div>
            ) : <p className="text-[16px] leading-relaxed">{m.r.answer}</p>}
            <SourceList sources={m.r.sources} />
            {m.r.answered && <p className="mt-3 text-xs text-muted">{t.asstDraftNote}</p>}
            {!m.r.answered && m.r.refusal_reason !== "emergency_or_out_of_scope" && <Link to="/experts" query={{ disease: ctx }} className="mt-3 inline-block font-bold text-paddy underline">{t.asstOfficerCta}</Link>}
          </Card>
        ))}
        {busy && <p role="status" className="text-muted">{t.asstThinking}</p>}
        <ErrorNote error={error} />
        <div ref={end} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(); }} className="mt-5">
        <label htmlFor="ask" className="sr-only">{t.asstTitle}</label>
        <textarea id="ask" rows={2} maxLength={500} value={mic.listening && mic.interim ? mic.interim : q} onChange={(e) => setQ(e.target.value)} placeholder={mic.listening ? t.listeningNow : t.asstPlaceholder}
          className="min-h-[72px] w-full rounded-xl border-2 border-line bg-surface p-3.5 text-[17px] focus:border-paddy" />
        <div className="mt-2 flex items-center justify-between gap-3">
          <span className="text-sm text-muted">{t.asstLeft.replace("{n}", n(q.length))}</span>
          <div className="flex items-center gap-2">
            {canListen() && (
              <Small icon={mic.listening ? "stop" : "mic"} aria-pressed={mic.listening} aria-label={t.micAria} disabled={busy}
                className={mic.listening ? "animate-pulse border-chilli text-chilli" : ""}
                onClick={() => (mic.listening ? mic.stop() : listen())}>{mic.listening ? t.micStop : t.micStart}</Small>
            )}
            <Button type="submit" className="min-h-[48px] px-5" disabled={busy || !q.trim()}>{t.asstSend}</Button>
          </div>
        </div>
        {canListen() ? (
          <div className="mt-3 space-y-2">
            {mic.error && <p role="alert" className="text-sm font-semibold text-chilli">{t[`micErr_${mic.error}`] ?? t.micErr_other}</p>}
            {canSpeak() && (voiceOk ? (
              <label className="flex items-start gap-3 text-[15px]">
                <input type="checkbox" className="mt-1 h-5 w-5 accent-[rgb(var(--paddy))]" checked={voiceMode} onChange={(e) => toggleVoice(e.target.checked)} />
                <span><b>{t.voiceMode}</b><span className="block text-sm text-muted">{t.voiceModeHint}</span></span>
              </label>
            ) : <p className="text-sm text-muted">{t.voiceNoVoice}</p>)}
            <p className="text-xs text-muted">{t.micPrivacy}</p>
          </div>
        ) : <p className="mt-3 text-sm text-muted">{t.micUnsupported}</p>}
      </form>
    </Page>
  );
}
