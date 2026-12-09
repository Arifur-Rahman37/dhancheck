import { useEffect, useRef } from "react";
import { Small } from "./kit";
import { useLang } from "../i18n";
import { canSpeak, useSpeaker, useVoiceStatus } from "../voice";

/** "Listen" button: reads `text` aloud with the phone's own voice. Nothing is shown if the browser cannot speak. */
export default function SpeakButton({ text, autoOnMount = false, className = "" }) {
  const { t, lang } = useLang();
  const { speaking, speak, stop } = useSpeaker(lang);
  const status = useVoiceStatus(lang);
  const first = useRef(autoOnMount);               // read aloud once when the screen opens, never again
  useEffect(() => {
    if (first.current && text) { first.current = false; speak(text); }
  }, [text, speak]);
  if (!canSpeak()) return null;
  if (status === "none") return <p className="text-sm text-muted">{t.voiceNoVoice}</p>;
  return (
    <Small icon={speaking ? "stop" : "speaker"} aria-pressed={speaking} onClick={() => (speaking ? stop() : speak(text))} className={className}>
      {speaking ? t.speakStop : t.speakBtn}
    </Small>
  );
}
