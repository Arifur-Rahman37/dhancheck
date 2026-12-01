import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api } from "./api";

export const DISEASES = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Sheath_Blight", "Tungro"]; // reportable
export const FALLBACK = { demo_mode: false, commission_rate: 0.1, hold_minutes: 10, k_min: 5, slot_minutes: 30, payment_mode: "simulated", diseases: [...DISEASES, "Normal_Leaf"], upazilas: [] };

const Ctx = createContext(FALLBACK);

export function ConfigProvider({ children }) {
  const [cfg, setCfg] = useState(FALLBACK);
  useEffect(() => {
    let live = true;
    api.config().then((c) => {
      if (live && c && typeof c === "object" && "demo_mode" in c) setCfg({ ...FALLBACK, ...c, upazilas: Array.isArray(c.upazilas) ? c.upazilas : [] });
    }).catch(() => { /* offline or old backend: fall back to defaults */ });
    return () => { live = false; };
  }, []);
  const value = useMemo(() => cfg, [cfg]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useConfig = () => useContext(Ctx);
