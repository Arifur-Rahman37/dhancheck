import Button from "../ui/Button";
import Icon from "../ui/Icons";
import { Notice } from "../ui/kit";
import { useLang } from "../i18n";
import { useOffline } from "../offline/useOffline";

/** Home-page card: keep the model on this phone so photos can be checked with no internet. */
export default function OfflineCard() {
  const { t, n } = useLang();
  const o = useOffline();
  if (!o.supported) return <p className="mt-6 max-w-md text-sm text-muted">{t.ofUnsupported}</p>;
  if (!o.installed && (o.offer === "unavailable" || o.offer === "outdated")) return <p className="mt-6 max-w-md text-sm text-muted">{o.offer === "outdated" ? t.ofOutdated : t.ofUnavailable}</p>;
  if (!o.installed && !o.offer) return null;           // the server did not answer yet (or we are offline with nothing kept)
  const pct = o.progress ? Math.round(o.progress.fraction * 100) : 0;
  return (
    <section aria-labelledby="offline-h" className="mt-8 max-w-md rounded-2xl border-[1.5px] border-line bg-surface p-4">
      <h2 id="offline-h" className="flex items-center gap-2 text-lg font-bold"><Icon name="download" size={20} className="text-paddy" />{t.ofTitle}</h2>
      {o.installed ? (
        <>
          <p className="mt-2 text-[15px] leading-snug" role="status">{t.ofReady}</p>
          <p className="mt-1 text-xs text-muted">{t.ofTagLabel}: {o.installed.model_tag}</p>
          <label className="mt-3 flex items-start gap-3 text-[15px]">
            <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-[rgb(var(--paddy))]" checked={o.mode === "device"} onChange={(e) => o.setMode(e.target.checked ? "device" : "auto")} />
            <span>{t.ofAlways}</span>
          </label>
          {o.outdated && (
            <Notice className="mt-3">{t.ofUpdate}
              <Button className="mt-2" variant="secondary" disabled={o.busy} onClick={o.install}>{o.busy ? t.ofInstalling.replace("{pct}", n(pct)) : t.ofUpdateBtn}</Button>
            </Notice>
          )}
          <Button className="mt-3" variant="ghost" icon="trash" onClick={o.remove}>{t.ofRemove}</Button>
        </>
      ) : (
        <>
          <p className="mt-2 text-[15px] leading-snug">{t.ofBody}</p>
          <p className="mt-2 text-sm text-muted">{t.ofSize.replace("{mb}", n(o.offer.mb))}</p>
          {o.busy ? (
            <div className="mt-3">
              <div className="h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={t.ofTitle}>
                <div className="h-full rounded-full bg-paddy transition-[width]" style={{ width: `${Math.max(3, pct)}%` }} />
              </div>
              <p className="mt-1.5 text-sm" role="status">{t.ofInstalling.replace("{pct}", n(pct))} · {t[`ofStage_${o.progress?.stage}`] ?? ""}</p>
              <Button className="mt-2" variant="ghost" onClick={o.cancel}>{t.ofCancel}</Button>
            </div>
          ) : (
            <Button className="mt-3" icon="download" onClick={o.install}>{t.ofInstall}</Button>
          )}
        </>
      )}
      {o.error && <p role="alert" className="mt-3 text-sm font-semibold text-chilli">{t[`ofErr_${o.error}`] ?? t.ofErr_other}</p>}
    </section>
  );
}
