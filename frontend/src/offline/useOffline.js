import { useCallback, useEffect, useRef, useState } from "react";
import { fetchManifest, getMode, installPack, installedManifest, packOutdated, packSupported, removePack, setMode as saveMode } from "./pack";

/** State and actions for the "check without internet" card. */
export function useOffline() {
  const supported = packSupported();
  const [installed, setInstalled] = useState(null);        // manifest of the kept pack, or null
  const [offer, setOffer] = useState(null);                // {mb} when the server has a pack to download, "unavailable"/"outdated" otherwise
  const [outdated, setOutdated] = useState(false);
  const [mode, setModeState] = useState(getMode);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(null);          // {fraction, stage}
  const [error, setError] = useState(null);
  const abort = useRef(null);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; abort.current?.abort(); }; }, []);

  const refresh = useCallback(async () => {
    if (!supported) return;
    const mine = await installedManifest();
    if (!live.current) return;
    setInstalled(mine);
    if (mine) { const o = await packOutdated(); if (live.current) setOutdated(o === true); return; }
    try {
      const m = await fetchManifest();
      if (live.current) setOffer({ mb: Math.round((m.onnx.bytes + (m.ood?.bytes || 0) + (typeof __ENGINE_BYTES__ === "number" ? __ENGINE_BYTES__ : 0)) / 1e6) });   // model + leaf data + the engine that runs it
    } catch (e) {
      if (live.current) setOffer(e.kind === "unavailable" ? (e.reason === "offline_model_outdated" ? "outdated" : "unavailable") : null);
    }
  }, [supported]);
  useEffect(() => { refresh(); }, [refresh]);

  const install = useCallback(async () => {
    setError(null); setBusy(true); setProgress({ fraction: 0, stage: "model" });
    abort.current = new AbortController();
    try {
      await installPack({ onProgress: (p) => live.current && setProgress(p), signal: abort.current.signal });
      setOutdated(false);
      await refresh();
    } catch (e) {
      if (e?.name !== "AbortError" && live.current) setError(e.kind === "network" ? "network" : e.kind === "checksum" ? "checksum" : "other");
    } finally {
      if (live.current) { setBusy(false); setProgress(null); }
    }
  }, [refresh]);

  const cancel = useCallback(() => abort.current?.abort(), []);
  const remove = useCallback(async () => { await removePack(); setModeState("auto"); setInstalled(null); setOutdated(false); await refresh(); }, [refresh]);
  const setMode = useCallback((m) => { saveMode(m); setModeState(m); }, []);
  return { supported, installed, offer, outdated, mode, busy, progress, error, install, cancel, remove, setMode, refresh };
}
