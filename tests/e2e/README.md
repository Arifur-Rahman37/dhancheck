# Real-browser checks (Playwright + headless Chromium)

These are not part of `pytest`/`vitest`: they start a real browser against a running server.
Needs `npm i playwright` (or the pre-installed one) and the built app (`cd frontend && npm run build`).

```
# a server on a throw-away database, with the demo accounts and the real model
DHAN_DEMO=1 DHAN_DEMO_SEED=1 DHAN_DB_URL=sqlite:////tmp/e2e.db python -m uvicorn backend.app.main:app --port 8126
BASE=http://localhost:8126 node tests/e2e/offline_ui.js          # keep the model on the phone, network off, check photos, remove
BASE=http://localhost:8126 node tests/e2e/call_two_browsers.js   # farmer + officer call each other (fake microphone), hang up
LIST=photos.json BASE=http://localhost:8126 node tests/e2e/offline_parity.js   # [["kind","path"],...] phone engine vs server, same photos
```
`offline_ui.js` and `call_two_browsers.js` print a JSON report and exit non-zero on failure. Screenshots go to `$SHOTS` (default: current folder).
