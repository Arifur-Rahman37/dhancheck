import { useId, useState } from "react";
import Button from "../ui/Button";
import Grains from "../ui/Grains";
import Icon from "../ui/Icons";
import LinkButton from "../ui/LinkButton";
import { AdviceCard, SaveShare } from "./Advice";
import { ContributeCard } from "./Contribute";
import { Frame } from "./Capture";
import SpeakButton from "../ui/SpeakButton";
import { Small, inputCls } from "../ui/kit";
import { DISEASE_NAMES, useLang } from "../i18n";
import { canSpeak, resultSpeech, useAutoRead } from "../voice";
import { packSupported } from "../offline/pack";

function Compare({ original, heatmap }) {
  const { t } = useLang();
  const [pos, setPos] = useState(55);
  const [ratio, setRatio] = useState(1);
  return (
    <div>
      <Frame>
        <div className="relative w-full" style={{ aspectRatio: ratio }}>
          <img src={original} alt="" className="absolute inset-0 h-full w-full object-fill"
            onLoad={(e) => e.currentTarget.naturalWidth && setRatio(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight)} />
          <img src={heatmap} alt="" data-testid="heatmap" className="absolute inset-0 h-full w-full object-fill" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }} />
          <div className="pointer-events-none absolute inset-y-0 w-1 -translate-x-1/2 bg-surface shadow-lg" style={{ left: `${pos}%` }}>
            <span className="absolute top-1/2 left-1/2 grid h-10 w-10 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-surface text-xs font-bold text-ink shadow-md">⇄</span>
          </div>
          <input type="range" min="0" max="100" value={pos} aria-label={t.sliderLabel} onChange={(e) => setPos(+e.target.value)} className="range-reveal absolute inset-0" />
        </div>
      </Frame>
      <div className="mt-2 flex justify-between text-sm font-medium text-muted"><span>{t.heatmap}</span><span>{t.original}</span></div>
      <p className="mt-2 text-sm text-muted">{t.heatNote}</p>
    </div>
  );
}

function Tag({ tone, kicker, title, sub, children }) {
  const band = { sprout: "bg-sprout", sonali: "bg-sonali", water: "bg-line", chilli: "bg-chilli" }[tone];
  return (
    <div className="tag-card pb-6 pt-10">
      <div className={`absolute inset-x-0 top-0 h-1.5 ${band}`} />
      <div className="px-6">
        <p className="text-sm font-semibold text-muted">{kicker}</p>
        <h1 className="font-display bn-lh mt-1 text-4xl font-extrabold leading-tight">{title}</h1>
        {sub && <p className="mt-1 text-base text-muted">{sub}</p>}
        {children}
      </div>
    </div>
  );
}

/** Read the result aloud: a button, and an optional "read automatically" switch (kept on this phone only). */
function ResultVoice({ text }) {
  const { t } = useLang();
  const [auto, setAuto] = useAutoRead();
  if (!canSpeak()) return null;
  return (
    <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
      <SpeakButton text={text} autoOnMount={auto} />
      <label className="flex items-center gap-2 text-sm text-muted">
        <input type="checkbox" className="h-5 w-5 accent-[rgb(var(--paddy))]" checked={auto} onChange={(e) => setAuto(e.target.checked)} />{t.autoRead}
      </label>
    </div>
  );
}

/** Field diary: give this check a plot name. Optional; the name and the check stay on this phone. */
function DiaryCard({ diary }) {
  const { t } = useLang();
  const id = useId();
  const [name, setName] = useState(diary.current || "");
  const kept = diary.current;
  const submit = (e) => { e.preventDefault(); diary.onTag(name); };
  return (
    <form onSubmit={submit} className="mt-8 rounded-2xl border-[1.5px] border-line bg-surface p-4" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`} className="text-lg font-bold">{t.dyPlot}</h2>
      <label htmlFor={`${id}-in`} className="mt-3 block text-[15px] font-bold">{t.dyPlotLabel}</label>
      <div className="mt-1.5 flex flex-wrap gap-2">
        <input id={`${id}-in`} list={`${id}-list`} value={name} maxLength={40} onChange={(e) => setName(e.target.value)} className={`${inputCls} min-w-0 flex-1`} />
        <datalist id={`${id}-list`}>{diary.plots.map((p) => <option key={p} value={p} />)}</datalist>
        <Small variant="primary" type="submit" icon="check" disabled={!name.trim() || name.trim() === kept}>{t.dyAdd}</Small>
      </div>
      <p className="mt-1.5 text-sm text-muted">{t.dyPlotHint}</p>
      {kept && (
        <p role="status" className="mt-3 flex flex-wrap items-center gap-x-3 text-[15px]">
          <span>{t.dySaved} <b>{kept}</b></span>
          {diary.open && <button type="button" onClick={diary.open} className="font-bold underline">{t.dyOpen}</button>}
        </p>
      )}
    </form>
  );
}

/** The check ran in the model kept on this phone: say so, and what is different (no heat-map, nothing sent). */
function DeviceNote({ reason }) {
  const { t } = useLang();
  return (
    <p role="note" className="mt-4 flex gap-2.5 rounded-2xl border-[1.5px] border-water/50 bg-surface p-4 text-[15px] leading-snug">
      <Icon name="shield" size={20} className="mt-0.5 shrink-0 text-paddy" />{reason === "offline" ? t.ofBannerNet : t.ofBannerChosen}
    </p>
  );
}

export default function Result({ result, previewUrl, photo, diary, onAgain, onRetry }) {
  const { t, lang, n } = useLang();
  const nameOf = (key) => DISEASE_NAMES[key]?.[lang] ?? key;
  const speech = resultSpeech(result, { t, lang, name: nameOf });

  if (result.status === "bad_photo" || result.status === "not_rice_leaf") {
    const notLeaf = result.status === "not_rice_leaf";
    const lines = notLeaf ? [t.notLeafBody] : result.quality.issues.map((k) => t[`issue_${k}`] ?? k);
    return (
      <section className="mx-auto max-w-xl px-5 pb-32 pt-8">
        <Tag tone="water" title={notLeaf ? t.notLeafTitle : t.badTitle}>
          <ul className="mt-4 space-y-2.5">
            {lines.map((line) => (
              <li key={line} className="flex gap-3 text-[17px]"><Icon name="alert" className="mt-0.5 shrink-0 text-sonali" />{line}</li>
            ))}
          </ul>
        </Tag>
        <ResultVoice text={speech} />
        {result.on_device && <DeviceNote reason={result.device_reason} />}
        {!result.on_device && <ContributeCard photo={photo} status={result.status} />}
        <Button className="mt-7 w-full" icon="camera" onClick={onAgain}>{t.tryAgain}</Button>
      </section>
    );
  }

  const unsure = result.status === "not_sure";
  const healthy = result.label === "Normal_Leaf";
  const pct = Math.round(result.confidence * 100);
  const others = Object.entries(result.probabilities).filter(([k]) => k !== (result.label ?? result.closest_class)).sort((a, b) => b[1] - a[1]).slice(0, 3);

  return (
    <section className="mx-auto max-w-xl px-5 pb-32 pt-8">
      <Tag tone={unsure ? "water" : healthy ? "sprout" : "sonali"} kicker={unsure ? "" : t.possible}
        title={unsure ? t.notSureTitle : nameOf(result.label)} sub={unsure ? null : (lang === "bn" ? DISEASE_NAMES[result.label]?.en : null)}>
        {unsure ? (
          <>
            <p className="mt-3 text-[17px] leading-relaxed">{t.notSureBody}</p>
            <p className="mt-3 text-[15px] leading-snug">{t.outsideNote}</p>
            <p className="mt-4 text-sm text-muted">{t.closest}: <b className="text-ink">{nameOf(result.closest_class)}</b> ({n(pct)}%)</p>
          </>
        ) : (
          <>
            <div className="mt-5 flex items-center justify-between gap-3">
              <Grains value={result.confidence} color={healthy ? "sprout" : "sonali"} label={t.grainsLabel.replace("{n}", n(Math.round(result.confidence * 10)))} />
              <p className="text-right text-2xl font-extrabold leading-none">{n(pct)}%<span className="block pt-1 text-sm font-medium text-muted">{t.sure}</span></p>
            </div>
            {healthy && <p className="mt-4 text-[15px] leading-snug">{t.healthyHint}</p>}
          </>
        )}
      </Tag>
      <ResultVoice text={speech} />
      {result.on_device && <DeviceNote reason={result.device_reason} />}

      {!unsure && result.heatmap_png_base64 && (
        <div className="mt-8">
          <h2 className="mb-3 text-xl font-bold">{t.whereLooked}</h2>
          <Compare original={previewUrl} heatmap={`data:image/png;base64,${result.heatmap_png_base64}`} />
        </div>
      )}

      {!unsure && (
        <div className="mt-8">
          <h2 className="text-xl font-bold">{t.others}</h2>
          <ul className="mt-3 space-y-2.5">
            {others.map(([k, v]) => (
              <li key={k} className="grid grid-cols-[1fr_auto] items-center gap-x-3 text-[15px]">
                <span>{nameOf(k)}</span><span className="font-bold tabular-nums">{n(Math.round(v * 100))}%</span>
                <span className="col-span-2 mt-1 block h-1.5 overflow-hidden rounded-full bg-line"><span className="block h-full rounded-full bg-paddy" style={{ width: `${Math.max(2, v * 100)}%` }} /></span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!unsure && <AdviceCard disease={result.label} />}
      {!unsure && <SaveShare disease={result.label} />}
      {diary && <DiaryCard diary={diary} />}
      {!result.on_device && <ContributeCard photo={photo} status={result.status} />}

      <div className="mt-8 rounded-2xl border border-line bg-surface p-4 text-[15px] leading-snug">
        <Icon name="shield" size={20} className="mb-1.5 text-paddy" />{t.noAdvice}
        <p className="mt-2 text-sm text-muted">{t.limitNote}</p>
      </div>
      <div className="mt-6 grid gap-3">
        <Button icon="camera" onClick={onAgain}>{t.checkAnother}</Button>
        <LinkButton to="/experts" query={{ disease: result.label || result.closest_class }} icon="user">{t.expertSoon}</LinkButton>
        {!unsure && <LinkButton to="/assistant" query={{ disease: result.label }} icon="chat">{t.resultAsk}</LinkButton>}
      </div>
      <p className="mt-6 text-center text-sm text-muted">{result.disclaimer?.[lang] ?? t.disclaimer}</p>
    </section>
  );
}

export function ErrorView({ kind, onRetry }) {
  const { t } = useLang();
  const hint = kind === "network" && packSupported();
  return (
    <section className="mx-auto max-w-xl px-5 pb-32 pt-10">
      <div role="alert" className="rounded-3xl border-2 border-chilli/50 bg-surface p-6">
        <Icon name="alert" size={28} className="text-chilli" />
        <p className="mt-3 text-xl font-bold leading-snug">{t[`err_${kind}`] ?? t.err_server}</p>
        {hint && <p className="mt-2 text-[15px] leading-snug text-muted">{t.ofHint}</p>}
        <Button className="mt-5" icon="retry" onClick={onRetry}>{t.tryAgain}</Button>
      </div>
    </section>
  );
}
