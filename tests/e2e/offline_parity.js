const { chromium } = require('playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://localhost:8000';
const list = JSON.parse(fs.readFileSync(process.env.LIST));
const mime = (p) => (/\.png$/i.test(p) ? 'image/png' : 'image/jpeg');
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 390, height: 900 } });
  await ctx.addInitScript(() => localStorage.setItem('dhancheck.debug', '1'));
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/ERR_TUNNEL/.test(m.text())) errs.push(m.text()); });
  await page.goto(BASE + '/');
  await page.waitForFunction(() => !!window.__dhancheckOffline);
  const t0 = Date.now();
  const man = await page.evaluate(() => window.__dhancheckOffline.install().then((m) => ({ tag: m.model_tag, bytes: m.onnx.bytes + m.ood.bytes })));
  const installMs = Date.now() - t0;
  const rows = [];
  let first = true;
  for (const [kind, path] of list) {
    const bytes = fs.readFileSync(path);
    const fd = new FormData(); fd.append('file', new Blob([bytes], { type: mime(path) }), 'x' + path.slice(path.lastIndexOf('.')));
    const sres = await fetch(BASE + '/api/predict', { method: 'POST', body: fd });
    if (!sres.ok) { rows.push({ kind, path, serverError: sres.status }); continue; }
    const s = await sres.json();
    const t1 = Date.now();
    const d = await page.evaluate(async ({ b64, type }) => { const u = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)); return window.__dhancheckOffline.check(u, type); }, { b64: bytes.toString('base64'), type: mime(path) });
    const ms = Date.now() - t1;
    if (first) { first = false; console.log('first on-device check took', ms, 'ms (includes loading the model)'); }
    rows.push({ kind, file: path.split('/').slice(-2).join('/'), s: { status: s.status, label: s.label, conf: s.confidence, issues: s.quality.issues, top: s.closest_class, fd: s.leaf_check && s.leaf_check.feature_distance, g: s.leaf_check && s.leaf_check.green_fraction },
      d: { status: d.status, label: d.label, conf: d.confidence, issues: d.quality.issues, top: d.closest_class, fd: d.leaf_check && d.leaf_check.feature_distance, g: d.leaf_check && d.leaf_check.green_fraction }, ms });
  }
  fs.writeFileSync(__dirname + '/parity_rows.json', JSON.stringify(rows, null, 1));
  const ok = rows.filter((r) => r.s);
  const sameStatus = ok.filter((r) => r.s.status === r.d.status);
  const bothOk = ok.filter((r) => r.s.status === 'ok' && r.d.status === 'ok');
  const sameLabel = bothOk.filter((r) => r.s.label === r.d.label);
  const dconf = ok.filter((r) => r.s.conf != null && r.d.conf != null && r.s.top === r.d.top).map((r) => Math.abs(r.s.conf - r.d.conf));
  const sorted = dconf.slice().sort((a, b) => a - b);
  const times = ok.map((r) => r.ms).sort((a, b) => a - b);
  const byStatus = {}; ok.forEach((r) => { const k = `${r.s.status}->${r.d.status}`; byStatus[k] = (byStatus[k] || 0) + 1; });
  console.log(JSON.stringify({ n: rows.length, serverErrors: rows.length - ok.length, installMs, installBytes: man.bytes, sameStatus: sameStatus.length, bothOk: bothOk.length, sameLabelWhenBothOk: sameLabel.length,
    maxAbsConfDiff: sorted.at(-1), p95ConfDiff: sorted[Math.floor(sorted.length * 0.95)], medianConfDiff: sorted[Math.floor(sorted.length / 2)], byStatus, medianMsPerPhoto: times[Math.floor(times.length / 2)], p95Ms: times[Math.floor(times.length * 0.95)], pageErrors: errs.slice(0, 5) }, null, 1));
  console.log('DISAGREEMENTS'); ok.filter((r) => r.s.status !== r.d.status || (r.s.label !== r.d.label)).forEach((r) => console.log(JSON.stringify({ file: r.file, s: r.s, d: r.d })));
  await browser.close();
})().catch((e) => { console.error('FAIL', e); process.exit(1); });
