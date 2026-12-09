// Voice for the assistant and the result screen: speech in and out through the browser's own Web Speech API.
// Nothing here is sent to the DhanCheck server. Whether the audio leaves the phone is up to the browser's speech
// service (Chrome sends it to Google), so the screen says so. Not every phone has a Bangla voice: we check and say so.
import { useCallback, useEffect, useRef, useState } from "react";

export const SPEECH_LANG = { bn: "bn-BD", en: "en-US" };
const BN_DIGITS = "০১২৩৪৫৬৭৮৯";
const bnNum = (x) => String(x).replace(/\d/g, (d) => BN_DIGITS[d]);

const Recognition = () => (typeof window === "undefined" ? null : window.SpeechRecognition || window.webkitSpeechRecognition || null);
export const canListen = () => !!Recognition();
export const canSpeak = () => typeof window !== "undefined" && !!window.speechSynthesis && typeof window.SpeechSynthesisUtterance === "function";

const norm = (l) => String(l || "").toLowerCase().replace("_", "-");

/** Best installed voice for "bn" or "en", or null. */
export function pickVoice(lang) {
  if (!canSpeak()) return null;
  const voices = window.speechSynthesis.getVoices?.() || [];
  const same = voices.filter((v) => norm(v.lang).startsWith(lang));
  const home = lang === "bn" ? "bn-bd" : "en-us";
  return same.find((v) => norm(v.lang) === home) || same[0] || null;
}

/** "ok": a voice for this language exists. "none": the phone lists voices but none for it. "unknown": list not loaded yet. */
export function voiceStatus(lang) {
  if (!canSpeak()) return "none";
  const voices = window.speechSynthesis.getVoices?.() || [];
  if (pickVoice(lang)) return "ok";
  return voices.length ? "none" : "unknown";
}

/** Re-renders when the phone finishes loading its voice list (it often does so after the page opens). */
export function useVoiceStatus(lang) {
  const [status, setStatus] = useState(() => voiceStatus(lang));
  useEffect(() => {
    setStatus(voiceStatus(lang));
    if (!canSpeak()) return undefined;
    const synth = window.speechSynthesis;
    const on = () => setStatus(voiceStatus(lang));
    synth.addEventListener?.("voiceschanged", on);
    return () => synth.removeEventListener?.("voiceschanged", on);
  }, [lang]);
  return status;
}

/** Split long text into short pieces: some phones cut off a single long utterance after about 15 seconds. */
export function chunkText(text, max = 180) {
  const clean = String(text || "").replace(/\s+/g, " ").trim();
  if (!clean) return [];
  const sentences = clean.match(/[^।.!?]+[।.!?]*/g) || [clean];
  const out = [];
  let cur = "";
  const push = () => { if (cur.trim()) out.push(cur.trim()); cur = ""; };
  for (const s of sentences) {
    if (s.length > max) {                       // one very long sentence: break on spaces
      push();
      let piece = "";
      for (const w of s.split(" ")) {
        if ((piece + " " + w).length > max) { if (piece.trim()) out.push(piece.trim()); piece = w; } else piece += " " + w;
      }
      cur = piece;
    } else if ((cur + s).length > max) { push(); cur = s; } else cur += s;
  }
  push();
  return out;
}

/** Text spoken for a photo result. Mirrors the screen: never more certain than the screen is. */
export function resultSpeech(result, { t, lang, name }) {
  const num = lang === "bn" ? bnNum : String;
  if (result.status === "bad_photo") return (result.quality?.issues || []).map((k) => t[`issue_${k}`] || k).join(" ") || t.badTitle;
  if (result.status === "not_rice_leaf") return `${t.notLeafTitle}. ${t.notLeafBody}`;
  if (result.status === "not_sure") return `${t.notSureTitle}. ${t.notSureBody} ${t.outsideNote}`;
  const pct = Math.round(result.confidence * 100);
  const healthy = result.label === "Normal_Leaf";
  return [`${t.possible}: ${name(result.label)}.`, t.voiceSure.replace("{n}", num(pct)), healthy ? t.healthyHint : "", t.voiceNoDose].filter(Boolean).join(" ");
}

/** Text spoken for an assistant answer: the copied passages, then a reminder that sources are on the screen. */
export function answerSpeech(r, t) {
  if (!r) return "";
  if (!r.answered) return r.answer || "";
  return `${(r.passages || []).map((p) => p.text).join(" ")} ${t.voiceSourcesOnScreen}`;
}

/** Text spoken for the advice card. */
export function adviceSpeech(a, t) {
  if (!a) return "";
  const bits = [a.summary];
  if (a.actions?.length) bits.push(`${t.adviceActions}. ${a.actions.slice(0, 3).map((x) => x.text).join(" ")}`);
  if (a.see_officer_if?.length) bits.push(`${t.adviceOfficer}. ${a.see_officer_if[0]}`);
  bits.push(t.voiceSourcesOnScreen);
  return bits.filter(Boolean).join(" ");
}

/** Read text aloud. speak(text, {onEnd}) returns false if nothing can be spoken. */
export function useSpeaker(lang) {
  const [speaking, setSpeaking] = useState(false);
  const token = useRef(0);
  const stop = useCallback(() => {
    token.current += 1;
    if (canSpeak()) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, []);
  useEffect(() => () => { token.current += 1; if (canSpeak()) window.speechSynthesis.cancel(); }, []);
  const speak = useCallback((text, { onEnd } = {}) => {
    const pieces = chunkText(text);
    if (!canSpeak() || !pieces.length || voiceStatus(lang) === "none") return false;
    window.speechSynthesis.cancel();
    const mine = ++token.current;
    const voice = pickVoice(lang);
    setSpeaking(true);
    pieces.forEach((piece, i) => {
      const u = new window.SpeechSynthesisUtterance(piece);
      u.lang = SPEECH_LANG[lang];
      if (voice) u.voice = voice;
      u.rate = 0.95;
      const last = i === pieces.length - 1;
      u.onend = () => { if (token.current !== mine) return; if (last) { setSpeaking(false); onEnd?.(); } };
      u.onerror = () => { if (token.current !== mine) return; setSpeaking(false); };
      window.speechSynthesis.speak(u);
    });
    return true;
  }, [lang]);
  return { speaking, speak, stop };
}

const ERRORS = { "not-allowed": "denied", "service-not-allowed": "denied", "no-speech": "nospeech", "audio-capture": "nomic", network: "network", "language-not-supported": "lang" };

/** Listen to one spoken sentence. start({onFinal}) calls onFinal(text) once; interim text is in `interim`. */
export function useListener(lang) {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState(null);
  const rec = useRef(null);
  const stop = useCallback(() => { try { rec.current?.stop(); } catch { /* already stopped */ } }, []);
  useEffect(() => () => { try { rec.current?.abort?.(); } catch { /* ignore */ } }, []);
  const start = useCallback(({ onFinal } = {}) => {
    const R = Recognition();
    if (!R) { setError("unsupported"); return false; }
    try { rec.current?.abort?.(); } catch { /* ignore */ }
    const r = new R();
    rec.current = r;
    r.lang = SPEECH_LANG[lang];
    r.interimResults = true;
    r.continuous = false;
    r.maxAlternatives = 1;
    let finalText = "", failed = false;
    r.onresult = (e) => {
      let live = "";
      for (let i = e.resultIndex ?? 0; i < e.results.length; i++) {
        const res = e.results[i];
        const text = res[0]?.transcript || "";
        if (res.isFinal) finalText += text; else live += text;
      }
      setInterim((finalText + live).trim());
    };
    r.onerror = (e) => { failed = true; setError(ERRORS[e.error] || "other"); };
    r.onend = () => {
      setListening(false); setInterim("");
      const text = finalText.trim();
      if (text) onFinal?.(text);
      else if (!failed) setError("nospeech");
    };
    setError(null); setInterim("");
    try { r.start(); setListening(true); } catch { setError("other"); return false; }
    return true;
  }, [lang]);
  return { listening, interim, error, start, stop, clearError: () => setError(null) };
}

/** "Read results aloud automatically": a per-phone convenience kept in localStorage (off by default). */
export function useAutoRead() {
  const [on, setOn] = useState(() => { try { return localStorage.getItem("dhancheck.autoread") === "1"; } catch { return false; } });
  const set = (v) => { setOn(v); try { localStorage.setItem("dhancheck.autoread", v ? "1" : "0"); } catch { /* private mode */ } };
  return [on, set];
}
