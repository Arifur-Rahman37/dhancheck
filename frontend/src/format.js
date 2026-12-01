import { useMemo } from "react";
import { num } from "./i18n";

const TZ = "Asia/Dhaka"; // slots are shown and entered in Bangladesh time (UTC+6, no daylight saving)
export const fmtVars = (s, o = {}) => String(s ?? "").replace(/\{(\w+)\}/g, (_, k) => o[k] ?? "");

/** Date, time and money formatting in the UI language, digits localised with num(). */
export function makeFmt(lang) {
  const loc = lang === "bn" ? "bn-BD" : "en-GB";
  const d = (iso, opts) => { try { return new Intl.DateTimeFormat(loc, { timeZone: TZ, ...opts }).format(new Date(iso)); } catch { return String(iso); } };
  return {
    day: (iso) => d(iso, { weekday: "short", day: "numeric", month: "short" }),
    date: (iso) => d(iso, { day: "numeric", month: "short", year: "numeric" }),
    time: (iso) => d(iso, { hour: "2-digit", minute: "2-digit", hour12: false }),
    dateTime: (iso) => d(iso, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }),
    taka: (n) => `৳${num(Math.round(Number(n) || 0).toLocaleString("en-US"), lang)}`,
    dayKey: (iso) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date(iso)),
  };
}
export const useFmt = (lang) => useMemo(() => makeFmt(lang), [lang]);

/** "2026-12-01" + "09:30" typed in Bangladesh time -> ISO UTC string for the API. */
export const dhakaToIso = (date, time) => new Date(`${date}T${time}:00+06:00`).toISOString();
