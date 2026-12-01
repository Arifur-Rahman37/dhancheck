import { useEffect, useRef } from "react";
import Button from "../ui/Button";
import Icon from "../ui/Icons";
import { DISEASE_NAMES, useLang } from "../i18n";

const SAMPLES = ["Blast", "Brown_Spot", "Bacterial_Leaf_Blight", "Narrow_Brown_Spot", "Sheath_Blight", "Tungro", "Normal_Leaf"];

export function Frame({ children, className = "" }) {
  return (
    <div className={`relative overflow-hidden rounded-3xl bg-line/40 ${className}`}>
      {children}
      <span className="pointer-events-none absolute inset-3 rounded-2xl" style={{
        background: "linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) top left/26px 4px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) top left/4px 26px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) top right/26px 4px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) top right/4px 26px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) bottom left/26px 4px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) bottom left/4px 26px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) bottom right/26px 4px no-repeat, linear-gradient(rgb(var(--sonali)),rgb(var(--sonali))) bottom right/4px 26px no-repeat",
      }} />
    </div>
  );
}

export default function Capture({ previewUrl, onFile, onCheck, onReset }) {
  const { t, lang } = useLang();
  const cam = useRef(null), gal = useRef(null);
  useEffect(() => { if (!previewUrl && cam.current) cam.current.value = ""; }, [previewUrl]);
  const pick = (e) => { const f = e.target.files?.[0]; if (f) onFile(f); };
  const loadSample = async (key) => {
    try {
      const blob = await (await fetch(`/samples/${key}.jpg`)).blob();
      onFile(new File([blob], `${key}.jpg`, { type: "image/jpeg" }));
    } catch { /* sample missing: ignore */ }
  };

  return (
    <section className="mx-auto max-w-xl px-5 pb-32 pt-8">
      {!previewUrl ? (
        <>
          <h1 className="font-display bn-lh text-3xl font-extrabold sm:text-4xl">{t.captureTitle}</h1>
          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            <Button icon="camera" onClick={() => cam.current?.click()}>{t.openCamera}</Button>
            <Button variant="secondary" icon="image" onClick={() => gal.current?.click()}>{t.openGallery}</Button>
          </div>
          <input ref={cam} data-testid="camera-input" type="file" accept="image/*" capture="environment" className="sr-only" onChange={pick} tabIndex={-1} aria-label={t.openCamera} />
          <input ref={gal} data-testid="gallery-input" type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={pick} tabIndex={-1} aria-label={t.openGallery} />
          <div className="mt-8">
            <h2 className="text-lg font-bold">{t.samplesTitle}</h2>
            <ul className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-7">
              {SAMPLES.map((k) => (
                <li key={k}>
                  <button type="button" data-testid={`sample-${k}`} onClick={() => loadSample(k)}
                    className="block w-full overflow-hidden rounded-xl border border-line bg-surface text-center active:scale-95">
                    <img src={`/samples/${k}.jpg`} alt={DISEASE_NAMES[k][lang]} className="aspect-square w-full object-cover" loading="lazy" />
                  </button>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-muted">{t.samplesNote}</p>
          </div>
          <div className="mt-9">
            <h2 className="text-lg font-bold">{t.tipsTitle}</h2>
            <ul className="mt-3 grid gap-2.5 sm:grid-cols-2">
              {[t.tip1, t.tip2, t.tip3, t.tip4].map((tip) => (
                <li key={tip} className="flex items-center gap-3 rounded-2xl border border-line bg-surface px-4 py-3.5 text-[15px]">
                  <Icon name="check" size={20} className="shrink-0 text-sprout" strokeWidth={2.6} />{tip}
                </li>
              ))}
            </ul>
          </div>
          <div className="mt-8 rounded-2xl border border-line bg-surface p-4 text-[15px] leading-snug">
            <h2 className="font-bold">{t.scopeTitle}</h2>
            <p className="mt-1">{t.scopeKnows}</p>
            <p className="mt-2 text-muted">{t.scopeNot}</p>
          </div>
        </>
      ) : (
        <>
          <h1 className="font-display bn-lh text-3xl font-extrabold">{t.previewTitle}</h1>
          <Frame className="mt-5 aspect-[4/5] sm:aspect-square">
            <img src={previewUrl} alt="" className="h-full w-full object-contain" />
          </Frame>
          <div className="mt-6 grid gap-3">
            <Button icon="leaf" onClick={onCheck}>{t.checkLeaf}</Button>
            <Button variant="ghost" icon="retry" onClick={onReset}>{t.chooseAnother}</Button>
          </div>
        </>
      )}
    </section>
  );
}
