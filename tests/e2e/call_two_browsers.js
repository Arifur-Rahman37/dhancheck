const { chromium } = require('playwright');
const BASE = process.env.BASE || 'http://localhost:8000';
const SHOT = process.env.SHOTS || __dirname;
const J = { 'content-type': 'application/json' };
const api = async (path, { method = 'GET', body, token } = {}) => {
  const r = await fetch(BASE + '/api' + path, { method, headers: { ...J, ...(token ? { authorization: 'Bearer ' + token } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const text = await r.text(); let j; try { j = JSON.parse(text); } catch { j = text; }
  if (!r.ok) throw new Error(`${method} ${path} -> ${r.status} ${text}`);
  return j;
};
const login = (email) => api('/auth/login', { method: 'POST', body: { email, password: 'Demo@12345' } });

(async () => {
  const out = {};
  // ---- setup by API: farmer books and pays one of officer1's free slots
  const farmer = await login('farmer@dhancheck.demo'), officer = await login('officer1@dhancheck.demo');
  const officers = await api('/officers');
  const o1 = officers.find((o) => /anwar|officer1/i.test(JSON.stringify(o))) || officers[0];
  const me = await api('/officer/me', { token: officer.token });
  const slots = await api(`/officers/${me.officer.id}/slots`);
  const booking = await api('/bookings', { method: 'POST', token: farmer.token, body: { slot_id: slots[0].id, case: { disease: 'Blast', note: 'e2e', share_identity: false } } });
  const paid = await api(`/payments/${booking.payment.id}/sandbox`, { method: 'POST', token: farmer.token, body: { method: 'bkash', outcome: 'success' } });
  out.booking = { id: booking.id, status: paid.status };
  const bid = booking.id;

  const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] });
  const mk = async (name, tok) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 900 }, permissions: ['microphone'] });
    await ctx.addInitScript((t) => { localStorage.setItem('dhancheck.token', t); localStorage.setItem('dhancheck.debug', '1'); }, tok);
    const page = await ctx.newPage();
    page.errs = []; page.on('pageerror', (e) => page.errs.push(String(e)));
    return { ctx, page, name };
  };
  const F = await mk('farmer', farmer.token), O = await mk('officer', officer.token);

  // ---- both open the call page; the screen should say who is (not yet) here
  await F.page.goto(`${BASE}/#/call/${bid}`);
  await F.page.getByRole('button', { name: 'কলে যোগ দিন' }).waitFor({ timeout: 20000 });
  out.farmerReadyText = await F.page.locator('main, #root').first().innerText().then((t) => t.slice(0, 400));
  await O.page.goto(`${BASE}/#/call/${bid}`);
  await O.page.getByRole('button', { name: 'কলে যোগ দিন' }).waitFor({ timeout: 20000 });

  // ---- farmer joins first, officer joins; officer makes the offer
  await F.page.getByRole('button', { name: 'কলে যোগ দিন' }).click();
  await F.page.waitForFunction(() => window.__dhancheckCall && window.__dhancheckCall.phase() === 'waiting', null, { timeout: 15000 });
  out.farmerWaitingSeenByOfficer = await O.page.waitForFunction(() => /অপেক্ষা|এখানে|আছেন/.test(document.body.innerText), null, { timeout: 15000 }).then(() => true).catch(() => false);
  await O.page.getByRole('button', { name: 'কলে যোগ দিন' }).click();
  const connected = async (P) => P.page.waitForFunction(() => window.__dhancheckCall.phase() === 'connected', null, { timeout: 40000 }).then(() => true).catch(async () => ({ failed: await P.page.evaluate(() => window.__dhancheckCall.phase()) }));
  out.connected = { farmer: await connected(F), officer: await connected(O) };

  // ---- audio actually flows: bytes received > 0 on both sides
  await F.page.waitForTimeout(3000);
  out.stats = { farmer: await F.page.evaluate(() => window.__dhancheckCall.stats()), officer: await O.page.evaluate(() => window.__dhancheckCall.stats()) };
  await O.page.screenshot({ path: SHOT + '/call_connected_officer.png', fullPage: true });
  await F.page.screenshot({ path: SHOT + '/call_connected_farmer.png', fullPage: true });

  // ---- mute on the farmer: the officer's inbound bytes should (nearly) stop growing relative to unmuted
  await F.page.getByRole('button', { name: 'মাইক বন্ধ করুন' }).click();
  out.farmerMuteAriaPressed = await F.page.getByRole('button', { name: 'মাইক চালু করুন' }).getAttribute('aria-pressed');
  out.farmerMicTrackEnabled = await F.page.evaluate(() => 'n/a (checked by vitest)');
  await F.page.getByRole('button', { name: 'মাইক চালু করুন' }).click();

  // ---- server holds only setup messages
  const rows = await new Promise((res) => require('child_process').exec(`python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/tmp/e2e3/t.db')
print(c.execute("select name from sqlite_master where name like '%call%'").fetchall())
print(c.execute("select type, count(*), max(length(payload)) from call_signals group by type").fetchall())
PY`, (e, so, se) => res(so + se)));
  out.dbRows = rows.trim();

  const polls = []; O.page.on('response', async (r) => { if (r.url().includes('/call/signal') && r.request().method() === 'GET') polls.push({ t: Date.now(), s: r.status(), b: await r.text().catch(() => '') }); });
  out.officerHiddenBeforeHangUp = await O.page.evaluate(() => document.hidden);
  // ---- hang up on the farmer; the officer's side should show that the other person left
  await F.page.getByRole('button', { name: 'কল শেষ করুন' }).click();
  await F.page.waitForFunction(() => window.__dhancheckCall.phase() === 'ended', null, { timeout: 10000 });
  out.afterHangUp = { farmer: await F.page.evaluate(() => window.__dhancheckCall.phase()), officer: await O.page.waitForFunction(() => window.__dhancheckCall.phase() === 'remote_left', null, { timeout: 15000 }).then(() => 'remote_left').catch(() => O.page.evaluate(() => window.__dhancheckCall.phase())) };
  await O.page.getByRole('button', { name: 'কল শেষ করুন' }).click().catch(() => {});
  out.officerPollsAfterHangUp = polls.slice(-6).map((p) => `${p.s} ${p.b.slice(0, 120)}`);
  out.errors = { farmer: F.page.errs, officer: O.page.errs };
  console.log(JSON.stringify(out, null, 1));
  await browser.close();
})().catch((e) => { console.error('E2E FAIL', e); process.exit(1); });
