import { useEffect, useState } from "react";
import { Frame } from "./Capture";
import { useLang } from "../i18n";

export default function Scanning({ previewUrl }) {
  const { t } = useLang();
  const [i, setI] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setI((x) => Math.min(x + 1, t.scanSteps.length - 1)), 1100);
    return () => clearInterval(id);
  }, [t.scanSteps.length]);
  return (
    <section className="mx-auto max-w-xl px-5 pb-32 pt-8" aria-live="polite">
      <h1 className="font-display bn-lh text-3xl font-extrabold">{t.scanning}</h1>
      <Frame className="mt-5 aspect-[4/5] sm:aspect-square">
        <img src={previewUrl} alt="" className="h-full w-full object-contain" />
        <div className="scan-line pointer-events-none absolute inset-x-3 h-1 rounded-full bg-sonali shadow-[0_0_22px_6px_rgb(var(--sonali)/.7)]" />
      </Frame>
      <p className="mt-5 flex items-center gap-3 text-lg font-medium">
        <span className="h-3 w-3 animate-pulse rounded-full bg-sprout" />{t.scanSteps[i]}…
      </p>
    </section>
  );
}
