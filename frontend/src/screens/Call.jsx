import { useEffect, useRef, useState } from "react";
import Button from "../ui/Button";
import { Card, ErrorNote, Notice, Page, Small, Spinner } from "../ui/kit";
import Icon from "../ui/Icons";
import { callApi } from "../callApi";
import { CallSession, isLive } from "../callSession";
import { fmtVars, useFmt } from "../format";
import { num, useLang } from "../i18n";
import { Link } from "../router";

const HangUpGlyph = () => (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 14.2c5.4-4.6 12.6-4.6 18 0l-2 2.7-3.5-1.4v-2.7c-1.7-.6-3.3-.6-5 0v2.7L5 16.9z" />
  </svg>
);

const blank = { phase: "idle", muted: false, remoteHere: false, error: null, remoteStream: null, connectedAt: null, endedAfterMs: null };

/** "03:07" in the UI language's digits. */
export const clock = (ms, lang) => {
  const s = Math.max(0, Math.floor(ms / 1000));
  return num(`${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`, lang);
};

/** Voice call with the officer (or the farmer) of one confirmed booking. `pollMs` is only for tests. */
export default function Call({ id, pollMs = 1000 }) {
  const { t, lang } = useLang();
  const fmt = useFmt(lang);
  const [info, setInfo] = useState(null);
  const [loadErr, setLoadErr] = useState(null);
  const [ice, setIce] = useState(null);
  const [view, setView] = useState(blank);
  const [joinErr, setJoinErr] = useState(null);
  const [now, setNow] = useState(() => Date.now());
  const session = useRef(null);
  const audio = useRef(null);
  const mounted = useRef(true);
  const phaseRef = useRef("idle");
  phaseRef.current = view.phase;
  const phase = view.phase;

  // The booking's call state, refreshed while we are not on the call (so "the officer is waiting" shows up).
  useEffect(() => {
    let on = true;
    const load = () => callApi.state(id).then((d) => { if (on) { setInfo(d); setLoadErr(null); } }, (e) => { if (on) setLoadErr(e); });
    load();
    callApi.ice().then((d) => { if (on) setIce(d); }, () => {});
    const iv = setInterval(() => { if (!isLive(phaseRef.current) && phaseRef.current !== "mic") load(); }, 5000);
    return () => { on = false; clearInterval(iv); };
  }, [id]);

  // Leaving the screen ends the call and gives the microphone back.
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; const s = session.current; if (s) { s.onChange = null; s.hangUp(true); } };
  }, []);

  // Remote voice into the <audio> element.
  useEffect(() => { if (audio.current) audio.current.srcObject = view.remoteStream || null; }, [view.remoteStream]);

  // A running clock while talking.
  useEffect(() => {
    if (phase !== "connected") return undefined;
    const iv = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(iv);
  }, [phase]);

  // A small read-only window into the call for tests and field debugging: only counters, never audio or setup messages.
  useEffect(() => {
    let on = false;
    try { on = import.meta.env.MODE !== "production" || localStorage.getItem("dhancheck.debug") === "1"; } catch { /* storage blocked */ }
    if (!on) return undefined;
    window.__dhancheckCall = { phase: () => phaseRef.current, stats: () => session.current?.stats() ?? null };
    return () => { delete window.__dhancheckCall; };
  }, []);

  const supported = typeof window !== "undefined" && !!window.RTCPeerConnection && !!navigator.mediaDevices?.getUserMedia;
  const insecure = typeof window !== "undefined" && window.isSecureContext === false;

  const join = async () => {
    setJoinErr(null);
    let cfg;
    try { cfg = await callApi.ice(); } catch (e) { setJoinErr(e); return; }
    setIce(cfg);
    const s = new CallSession({ bid: id, role: info.role, ice: cfg, api: callApi, pollMs, onChange: (v) => { if (mounted.current) setView(v); } });
    session.current = s;
    await s.join();
  };
  const hangUp = () => session.current?.hangUp(true);

  const role = info?.role;
  const name = info ? (role === "farmer" ? info.officer_label : info.farmer_label) : "";
  const backTo = role === "officer" ? "/officer" : "/bookings";
  const backLabel = role === "officer" ? t.clBackOfficer : t.clBackFarmer;
  const duration = view.connectedAt ? clock(now - view.connectedAt, lang) : clock(0, lang);

  const statusText = {
    mic: t.clAskingMic, waiting: fmtVars(t.clWaiting, { name }), connecting: t.clConnecting, connected: t.clConnected, unstable: t.clUnstable,
    remote_left: fmtVars(t.clRemoteLeft, { name }), ended: view.endedAfterMs != null ? fmtVars(t.clEndedFor, { time: clock(view.endedAfterMs, lang) }) : t.clEnded,
    failed: t.clFailedTitle, lost: t.clLostTitle, closed: t.clClosedNow,
  }[phase] || "";

  const BackLink = () => <Link to={backTo} className="mt-4 inline-flex min-h-[44px] items-center font-bold underline">{backLabel}</Link>;
  const JoinButton = ({ label }) => (
    <>
      {!supported && <Notice tone="red">{t.clUnsupported}</Notice>}
      {insecure && <Notice tone="red">{t.clInsecure}</Notice>}
      <Button className="mt-5 w-full" icon="mic" disabled={!supported || insecure} onClick={join}>{label}</Button>
    </>
  );

  let body = null;
  if (loadErr && !info) body = null;
  else if (!info) body = <Spinner />;
  else if (phase === "idle" || phase === "ended") {
    body = !info.allowed && phase === "idle" ? (
      <Card>
        <Notice tone="amber" className="!mb-0">{fmtVars(t[`clClosed_${info.reason}`] || t.clClosedNow, { time: fmt.dateTime(info.opens_at) })}</Notice>
        <p className="mt-3 text-sm text-muted">{t.clWindow}</p>
        <BackLink />
      </Card>
    ) : (
      <Card>
        {phase === "ended" && <p className="mb-3 text-lg font-bold">{statusText}</p>}
        <p className="text-[17px] leading-snug">{t.clReadyBody}</p>
        <p className="mt-3 text-[15px] font-semibold">{fmtVars(info.other_present ? t.clOtherHere : t.clOtherNotYet, { name })}</p>
        {view.error && <p role="alert" className="mt-3 rounded-xl border-2 border-chilli/40 bg-chilli/10 px-4 py-3 text-[15px] font-semibold">{t[`clMic_${view.error}`] || t.clMic_other}</p>}
        <JoinButton label={phase === "ended" ? t.clJoinAgain : t.clJoin} />
        <BackLink />
      </Card>
    );
  } else if (phase === "failed" || phase === "lost" || phase === "closed") {
    body = (
      <Card>
        <h2 className="text-xl font-bold">{statusText}</h2>
        <p className="mt-2 text-[16px] leading-snug">{phase === "failed" ? t.clFailedBody : phase === "lost" ? t.clLostBody : t.clWindow}</p>
        {phase !== "closed" && <JoinButton label={t.clJoinAgain} />}
        <BackLink />
      </Card>
    );
  } else {
    const talking = phase === "connected";
    body = (
      <Card className="text-center">
        <div className={`mx-auto mb-4 grid h-24 w-24 place-items-center rounded-full ${talking ? "bg-sprout/25 text-paddy" : "animate-pulse bg-sonali/30 text-ink"}`} aria-hidden="true"><Icon name="mic" size={40} /></div>
        {talking || phase === "unstable" ? <p className="font-display text-5xl font-extrabold tabular-nums" aria-label={`${t.clDuration}: ${duration}`}>{duration}</p> : null}
        <p className="mt-2 text-lg font-bold">{statusText}</p>
        {view.muted && <p className="mt-2 text-[15px] text-muted">{t.clMuted}</p>}
        <div className="mt-6 grid gap-3">
          {(talking || phase === "unstable") && <Small icon="mic" aria-pressed={view.muted} className="!min-h-[52px] !text-base" onClick={() => session.current?.setMuted(!view.muted)}>{view.muted ? t.clUnmute : t.clMute}</Small>}
          <button type="button" onClick={hangUp} className="inline-flex min-h-[52px] items-center justify-center gap-2.5 rounded-2xl border-2 border-chilli/60 bg-surface px-6 text-lg font-bold text-chilli transition hover:border-chilli"><HangUpGlyph />{t.clHangUp}</button>
        </div>
      </Card>
    );
  }

  return (
    <Page title={t.clTitle} sub={info ? `${fmtVars(t.clWith, { name })} · ${fmt.dateTime(info.slot.starts_at)}` : undefined}>
      <ErrorNote error={loadErr || joinErr} />
      {info?.window_relaxed && info.allowed && <Notice tone="amber">{t.clRelaxed}</Notice>}
      {body}
      <p role="status" aria-live="polite" aria-label={t.clLive} className="sr-only">{statusText}</p>
      <audio ref={audio} autoPlay playsInline />
      <p className="mt-6 flex items-start gap-2 text-sm text-muted"><Icon name="shield" size={18} className="mt-0.5 shrink-0 text-paddy" /><span>{ice?.relay_only ? t.clPrivacyRelay : t.clPrivacy}</span></p>
    </Page>
  );
}
