import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AuthProvider } from "./auth";
import { ConfigProvider } from "./config";
import { LangProvider } from "./i18n";
import { checkOnDevice, installPack, installedManifest, removePack } from "./offline/pack";
import "./index.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode><LangProvider><ConfigProvider><AuthProvider><App /></AuthProvider></ConfigProvider></LangProvider></React.StrictMode>
);

// Lets the app open with no internet once the offline pack was kept (public/sw.js). Needs https or localhost.
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => { /* not a secure page, or blocked: the app still works online */ }); });
}

// A small window into the offline check for tests and field debugging (counters and results only). Off in production unless localStorage dhancheck.debug = "1".
try {
  if (import.meta.env.MODE !== "production" || localStorage.getItem("dhancheck.debug") === "1") {
    window.__dhancheckOffline = { install: () => installPack(), remove: removePack, manifest: installedManifest, check: async (bytes, type = "image/jpeg") => checkOnDevice(new Blob([bytes], { type })) };
  }
} catch { /* storage blocked */ }
