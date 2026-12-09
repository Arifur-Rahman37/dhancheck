const { chromium } = require('playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://localhost:8000';
const P = { blast: __dirname + '/../../frontend/public/samples/Blast.jpg', streak: __dirname + '/../../docs/demo_photos/03_tip_streak_b.jpg', coffee: __dirname + '/not_a_leaf.jpg' };
const out = { steps: [] };
const step = (s) => out.steps.push(s);
const server = async (f) => { const fd = new FormData(); fd.append('file', new Blob([fs.readFileSync(f)], { type: 'image/jpeg' }), 'x.jpg'); const r = await (await fetch(BASE + '/api/predict?lang=bn', { method: 'POST', body: fd })).json(); return { status: r.status, label: r.label, label_name: r.label_name, conf: r.confidence }; };
(async () => {
  out.server = { blast: await server(P.blast), streak: await server(P.streak), coffee: await server(P.coffee) };
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 390, height: 900 }, serviceWorkers: 'allow' });
  const page = await ctx.newPage();
  const errs = []; page.on('pageerror', (e) => errs.push(String(e).slice(0, 200)));
  const predicts = []; page.on('request', (r) => { if (r.url().includes('/api/predict')) predicts.push(r.url()); });
  await page.goto(BASE + '/');
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));

  const install = page.getByRole('button', { name: 'ফোনে নামিয়ে রাখুন' });
  await install.waitFor({ timeout: 20000 });
  await install.click();
  await page.getByText(/তৈরি। নেট না থাকলে/).waitFor({ timeout: 90000 });
  step('installed from the UI');
  await page.screenshot({ path: (process.env.SHOTS || '.') + '/offline_card_ready.png', fullPage: true });

  const check = async (file) => {
    await page.getByRole('button', { name: 'ছবি দিন' }).first().click();
    await page.getByTestId('gallery-input').setInputFiles(file);
    await page.getByRole('button', { name: 'পাতাটি পরীক্ষা করুন' }).click();
  };
  const home = async () => { await page.goto(BASE + '/'); await page.getByRole('heading', { level: 1 }).first().waitFor({ timeout: 20000 }); };

  // -------- no internet at all
  await ctx.setOffline(true);
  await page.reload();
  await page.getByText(/তৈরি। নেট না থাকলে/).waitFor({ timeout: 20000 });
  step('app + pack open with the network off');
  out.offline = {};
  for (const k of ['blast', 'streak', 'coffee']) {
    if (k !== 'blast') await home();
    const t0 = Date.now();
    await check(P[k]);
    await page.getByText(/নেট না থাকায় ফোনের মডেলে পরীক্ষা হয়েছে/).waitFor({ timeout: 60000 });
    const ms = Date.now() - t0;
    const text = await page.locator('main, #root').first().innerText();
    out.offline[k] = { ms, h1: await page.getByRole('heading', { level: 1 }).first().innerText(), hasServerLabel: out.server[k].label_name ? text.includes(out.server[k].label_name.bn) : null, hasAdviceHeading: /করণীয়|ব্যবস্থা|পরামর্শ/.test(text), heatmapImg: await page.locator('img[alt*="হিটম্যাপ"], img[alt*="heat"]').count() };
    if (k === 'blast') await page.screenshot({ path: (process.env.SHOTS || '.') + '/offline_result.png', fullPage: true });
    step('offline check: ' + k);
  }
  out.offline.requestsToPredict = predicts.length;

  // -------- back online: the server answers unless the person chose "always on the phone"
  await ctx.setOffline(false);
  await home();
  const b0 = predicts.length;
  await check(P.blast);
  await page.getByRole('heading', { level: 1 }).first().waitFor({ timeout: 60000 });
  await page.waitForTimeout(800);
  out.online = { usedServer: predicts.length > b0, deviceBanner: await page.getByText(/ফোনের মডেলে পরীক্ষা হয়েছে|আপনার ফোনেই হয়েছে/).count() };
  await home();
  await page.getByLabel(/নেট থাকলেও ফোনেই পরীক্ষা করুন/).check();
  const b1 = predicts.length;
  await check(P.blast);
  await page.getByText(/এই পরীক্ষা আপনার ফোনেই হয়েছে/).waitFor({ timeout: 60000 });
  out.chosen = { sentPhotoToServer: predicts.length > b1 };
  await page.screenshot({ path: (process.env.SHOTS || '.') + '/offline_chosen.png', fullPage: true });
  step('online + chosen device mode');

  await home();
  await page.getByRole('button', { name: 'ফোন থেকে মুছুন' }).click();
  await page.getByRole('button', { name: 'ফোনে নামিয়ে রাখুন' }).waitFor({ timeout: 20000 });
  out.afterRemove = await page.evaluate(async () => { const o = {}; for (const k of await caches.keys()) o[k] = (await (await caches.open(k)).keys()).length; return o; });
  await page.waitForTimeout(1500);
  await page.reload();
  await page.getByRole('button', { name: 'ফোনে নামিয়ে রাখুন' }).waitFor({ timeout: 20000 });
  await page.waitForTimeout(1500);
  out.afterRemoveAndReload = await page.evaluate(async () => { const o = {}; for (const k of await caches.keys()) o[k] = (await (await caches.open(k)).keys()).map(r => new URL(r.url).pathname).filter(x => k.includes('offline')); return o; });
  // offline again with no pack: the check must fail kindly, not pretend
  await ctx.setOffline(true);
  await page.reload();
  await check(P.blast);
  await page.waitForTimeout(2500);
  out.offlineWithoutPack = (await page.locator('#root').innerText()).slice(0, 300);
  step('removed');
  out.errors = errs;
  console.log(JSON.stringify(out, null, 1));
  await browser.close();
})().catch((e) => { console.error('E2E FAIL', e.message.split('\n').slice(0, 3).join(' | ')); console.log(JSON.stringify(out, null, 1)); process.exit(1); });
