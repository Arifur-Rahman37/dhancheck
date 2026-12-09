import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { statSync } from "node:fs";

// The in-browser model engine (onnxruntime WASM) is part of what the phone downloads for offline checks; the home-page card
// adds its real size to the model's, so the number the person sees is the whole download, not just the model.
let engineBytes = 15_000_000;
try { engineBytes = statSync("node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm").size + 600_000; } catch { /* keep the estimate */ }   // + the app's own js/css

export default defineConfig({
  plugins: [react()],
  define: { __ENGINE_BYTES__: JSON.stringify(engineBytes) },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { environment: "jsdom", globals: true, setupFiles: "./tests/setup.js", css: false },
});
