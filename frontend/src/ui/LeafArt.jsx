// Hero illustration: one leaf with blast-style lesions, tied to a specimen tag.
import Grains from "./Grains";
import { useLang } from "../i18n";

export default function LeafArt() {
  const { t, n } = useLang();
  const spots = [[150, 148, 22, 7, 0.3], [212, 128, 15, 5, 0.55], [262, 140, 18, 6, 0.8]];
  return (
    <div className="relative mx-auto w-full max-w-[420px] select-none" aria-hidden="false">
      <svg viewBox="0 0 420 330" className="w-full" role="img" aria-label={t.exampleNote}>
        <g transform="rotate(-16 210 150)">
          <path d="M20 160C100 70 300 60 410 150 300 245 100 250 20 160Z" fill="rgb(var(--sprout))" />
          <path d="M20 160C140 156 290 152 410 150" stroke="rgb(var(--surface))" strokeWidth="3.5" fill="none" opacity=".75" strokeLinecap="round" />
          <g stroke="rgb(var(--surface))" strokeWidth="1.4" fill="none" opacity=".35">
            <path d="M90 158 140 118M90 158 140 198M190 156 245 108M190 156 245 204M290 154 340 118M290 154 340 190" />
          </g>
          {spots.map(([x, y, rx, ry, d], i) => (
            <g key={i} className="lesion" style={{ animationDelay: `${0.3 + d}s` }}>
              <ellipse cx={x} cy={y} rx={rx} ry={ry} fill="#7a4a1d" />
              <ellipse cx={x} cy={y} rx={rx * 0.5} ry={ry * 0.45} fill="#d8cfa8" />
            </g>
          ))}
        </g>
        <g fill="none" stroke="rgb(var(--sonali))" strokeWidth="4" strokeLinecap="round">
          <path d="M66 70V40h30M330 40h30v30M66 250v30h30M360 250v30h-30" />
        </g>
        <path d="M300 205C318 238 322 258 320 276" stroke="rgb(var(--ink))" strokeWidth="1.5" fill="none" strokeDasharray="3 4" opacity=".6" />
      </svg>
      <div className="tag-sway absolute -bottom-6 right-0 w-[236px] sm:right-2">
        <div className="tag-card px-4 pb-4 pt-9">
          <p className="text-xs font-medium text-muted">{t.example} · {t.exampleNote}</p>
          <p className="font-display mt-1 text-2xl font-extrabold leading-tight">{t.exampleName}</p>
          <div className="mt-3"><Grains value={0.9} color="sonali" label={t.grainsLabel.replace("{n}", n(9))} /></div>
        </div>
      </div>
    </div>
  );
}
