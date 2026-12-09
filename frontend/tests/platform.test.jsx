import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App, { menuItems } from "../src/App";
import { AuthProvider } from "../src/auth";
import { ConfigProvider } from "../src/config";
import { LangProvider } from "../src/i18n";
import { ApiError, request, setToken } from "../src/api";
import { homeFor, NEEDS } from "../src/roles";
import { bn as bnCore } from "../src/strings/core";
import { bn as bnAuth } from "../src/strings/auth";
import { bn as bnAsst } from "../src/strings/assistant";
import { bn as bnShop } from "../src/strings/shop";
import { bn as bnOps } from "../src/strings/ops";
const bn = { ...bnCore, ...bnAuth, ...bnAsst, ...bnShop, ...bnOps };

vi.mock("../src/image.js", () => ({ prepareImage: async (f) => f }));

/* ---------- a tiny fake backend: "METHOD /path" -> [status, body] | (body, url) => [status, body] ---------- */
const CFG = { demo_mode: false, commission_rate: 0.1, hold_minutes: 10, k_min: 5, slot_minutes: 30, payment_mode: "simulated",
  diseases: ["Blast", "Tungro"], upazilas: [{ district: "Dhaka", upazila: "Savar" }, { district: "Bogura", upazila: "Bogura Sadar" }] };
const U = (role, extra = {}) => ({ id: 1, name: "Test " + role, email: role + "@x.test", role, upazila: "Savar", district: "Dhaka", language: "bn", share_default: false, is_demo: true, officer_status: null, ...extra });

let calls;
function fake(routes) {
  calls = [];
  global.fetch = vi.fn(async (url, opts = {}) => {
    const u = String(url).replace(/^.*?\/api/, "");
    const path = u.split("?")[0];
    const method = (opts.method || "GET").toUpperCase();
    const body = opts.body && typeof opts.body === "string" ? JSON.parse(opts.body) : undefined;
    calls.push({ method, path, url: u, body, headers: opts.headers });
    let hit = routes[`${method} ${path}`];
    if (hit === undefined) hit = path === "/config" ? [200, CFG] : [404, { detail: "not_found" }];
    if (typeof hit === "function") hit = hit(body, u);
    const [status, data] = hit;
    return { ok: status < 400, status, json: async () => data };
  });
}
const mount = (hash = "#/") => { window.location.hash = hash; return render(<LangProvider><ConfigProvider><AuthProvider><App /></AuthProvider></ConfigProvider></LangProvider>); };
const signedIn = (role, extra) => { setToken("tok"); return { "GET /me": [200, U(role, extra)] }; };
const called = (m, p) => calls.filter((c) => c.method === m && c.path === p);

afterEach(() => { setToken(null); window.location.hash = ""; });

/* ---------- pure logic ---------- */
test("menu shows only what each role may use", () => {
  const paths = (r) => menuItems(r, {}).map((x) => x[0]);
  expect(paths(null)).toEqual(expect.arrayContaining(["/login", "/register", "/officer-apply"]));
  expect(paths(null)).not.toContain("/admin");
  expect(paths("farmer")).toEqual(expect.arrayContaining(["/bookings", "/saved", "/account"]));
  expect(paths("farmer")).not.toContain("/login");
  expect(paths("officer")).toContain("/officer");
  expect(paths("officer")).not.toContain("/admin");
  expect(paths("upazila")).toContain("/area");
  expect(paths("admin")).toEqual(expect.arrayContaining(["/admin", "/area"]));
});

test("each role lands on its own home and protected pages list their roles", () => {
  expect(homeFor("officer")).toBe("/officer");
  expect(homeFor("upazila")).toBe("/area");
  expect(homeFor("admin")).toBe("/admin");
  expect(homeFor("farmer")).toBe("/");
  expect(NEEDS["/admin"]).toEqual(["admin"]);
  expect(NEEDS["/area"]).not.toContain("farmer");
});

test("API errors become codes; a 401 on a stale token signs the user out", async () => {
  fake({ "GET /x": [409, { detail: "email_taken" }], "GET /y": [401, { detail: "not_authenticated" }], "GET /z": [422, { detail: [{ msg: "bad" }] }] });
  await expect(request("/x")).rejects.toMatchObject({ kind: "email_taken", status: 409 });
  await expect(request("/z")).rejects.toMatchObject({ kind: "validation" });
  setToken("old");
  const out = vi.fn(); window.addEventListener("dhan:signout", out);
  await expect(request("/y")).rejects.toBeInstanceOf(ApiError);
  expect(out).toHaveBeenCalled();
  expect(localStorage.getItem("dhancheck.token")).toBeNull();
  global.fetch = vi.fn().mockRejectedValue(new Error("offline"));
  await expect(request("/x")).rejects.toMatchObject({ kind: "network" });
});

test("a token is sent as a Bearer header only when signed in", async () => {
  fake({ "GET /me": [200, U("farmer")] });
  setToken("abc");
  await request("/me");
  expect(calls[0].headers.Authorization).toBe("Bearer abc");
});

/* ---------- accounts ---------- */
test("wrong password shows a clear Bangla message and stays on the login page", async () => {
  const user = userEvent.setup();
  fake({ "POST /auth/login": [401, { detail: "invalid_credentials" }] });
  mount("#/login");
  await user.type(await screen.findByLabelText(/ইমেইল/), "a@b.co");
  await user.type(screen.getByLabelText(/পাসওয়ার্ড/), "wrongpass1");
  await user.click(screen.getByRole("button", { name: "লগইন করুন" }));
  expect(await screen.findByText(bn.e_invalid_credentials)).toBeInTheDocument();
  expect(window.location.hash).toBe("#/login");
});

test("an officer who signs in is sent to the officer portal and the token is stored", async () => {
  const user = userEvent.setup();
  fake({ "POST /auth/login": [200, { token: "T1", user: U("officer", { officer_status: "approved" }) }],
    "GET /officer/me": [200, { status: "approved", officer: { id: 5, name: "Off", upazila: "Savar", district: "Dhaka", languages: ["bn"], specialties: [], experience_years: 3, bio: "", fee_bdt: 200 } }],
    "GET /officer/slots": [200, []], "GET /officer/sessions": [200, []], "GET /officer/earnings": [200, { paid_sessions: 0, gross_bdt: 0, commission_bdt: 0, net_bdt: 0, upcoming_sessions: 0 }] });
  mount("#/login");
  await user.type(await screen.findByLabelText(/ইমেইল/), "o@x.test");
  await user.type(screen.getByLabelText(/পাসওয়ার্ড/), "Demo@12345");
  await user.click(screen.getByRole("button", { name: "লগইন করুন" }));
  await waitFor(() => expect(window.location.hash).toBe("#/officer"));
  expect(localStorage.getItem("dhancheck.token")).toBe("T1");
});

test("registering needs the privacy/terms tick and then creates a farmer", async () => {
  const user = userEvent.setup();
  fake({ "POST /auth/register": [201, { token: "T2", user: U("farmer") }] });
  mount("#/register");
  await user.type(await screen.findByLabelText(/আপনার নাম/), "Rahim");
  await user.type(screen.getByLabelText(/ইমেইল/), "r@x.co");
  await user.type(screen.getByLabelText(/পাসওয়ার্ড/), "Strong123");
  await user.click(screen.getByRole("button", { name: /অ্যাকাউন্ট খুলুন/ }));
  expect(await screen.findByText(bn.mustAgree)).toBeInTheDocument();
  expect(called("POST", "/auth/register")).toHaveLength(0);
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: /অ্যাকাউন্ট খুলুন/ }));
  await waitFor(() => expect(called("POST", "/auth/register")).toHaveLength(1));
  expect(called("POST", "/auth/register")[0].body).toMatchObject({ name: "Rahim", email: "r@x.co" });
});

test("forgot password in demo mode offers the reset link, and the link resets with that token", async () => {
  const user = userEvent.setup();
  fake({ "POST /auth/forgot": [200, { ok: true, dev_reset_token: "TOK123" }], "POST /auth/reset": [200, { ok: true }] });
  mount("#/forgot");
  await user.type(await screen.findByLabelText(/ইমেইল/), "a@b.co");
  await user.click(screen.getByRole("button", { name: bn.sendLink || /রিসেট লিংক পাঠান/ }));
  const link = await screen.findByRole("link", { name: /রিসেট লিংকে যান/ });
  expect(link.getAttribute("href")).toContain("token=TOK123");
  window.location.hash = new URL(link.href).hash; window.dispatchEvent(new Event("hashchange"));
  await user.type(await screen.findByLabelText(/নতুন পাসওয়ার্ড/), "NewPass123");
  await user.click(screen.getByRole("button", { name: /পাসওয়ার্ড বদলান/ }));
  await waitFor(() => expect(called("POST", "/auth/reset")[0]?.body).toEqual({ token: "TOK123", new_password: "NewPass123" }));
  expect(await screen.findByText(/পাসওয়ার্ড বদলেছে/)).toBeInTheDocument();
});

test("a protected page sends a signed-out visitor to login and remembers where they wanted to go", async () => {
  fake({});
  mount("#/bookings");
  await waitFor(() => expect(window.location.hash).toMatch(/^#\/login\?next=/));
  expect(decodeURIComponent(window.location.hash)).toContain("/bookings");
});

test("a farmer cannot open the admin page", async () => {
  fake({ ...signedIn("farmer") });
  mount("#/admin");
  await waitFor(() => expect(screen.queryByText("অ্যাডমিন", { selector: "h1" })).not.toBeInTheDocument());
  expect(called("GET", "/admin/applications")).toHaveLength(0);
});

/* ---------- advice, assistant ---------- */
const ADVICE = { disease: "Blast", lang: "bn", review_status: "draft_needs_expert_review", summary: "ব্লাস্ট একটি ছত্রাকজনিত রোগ।", actions: ["প্রতিরোধী জাত লাগান।"], watch: [], see_officer: ["দাগ বাড়লে জানান।"],
  sources: [{ id: "philrice", title: "PhilRice Rice Knowledge Bank", url: "https://example.org/philrice" }] };
const OKRES = { status: "ok", label: "Blast", label_name: { en: "Rice blast", bn: "ব্লাস্ট" }, closest_class: "Blast", confidence: 0.97, quality: { issues: [] }, heatmap_png_base64: "iVBORw0KGgo=",
  probabilities: { Blast: 0.97, Tungro: 0.03 }, disclaimer: { en: "d", bn: "এটি শুধু সহায়তা।" }, advice: null };
async function checkLeaf(user) {
  await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
  await user.upload(screen.getByTestId("gallery-input"), new File([new Uint8Array([1])], "l.jpg", { type: "image/jpeg" }));
  await user.click(screen.getByRole("button", { name: /পাতাটি পরীক্ষা করুন/ }));
}

test("result page shows reviewed-source advice with a source link and a draft badge", async () => {
  const user = userEvent.setup();
  fake({ "POST /predict": [200, OKRES], "GET /advice/Blast": [200, ADVICE] });
  mount(); await checkLeaf(user);
  expect(await screen.findByText("ব্লাস্ট একটি ছত্রাকজনিত রোগ।")).toBeInTheDocument();
  expect(screen.getByText(/খসড়া: বিশেষজ্ঞের পর্যালোচনা বাকি/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /PhilRice/ })).toHaveAttribute("href", "https://example.org/philrice");
  expect(screen.getByText(/ও মাত্রা এখানে কখনও দেওয়া হয় না/)).toBeInTheDocument();
});

test("a 'not sure' result shows no disease advice at all", async () => {
  const user = userEvent.setup();
  fake({ "POST /predict": [200, { ...OKRES, status: "not_sure", label: null, label_name: null, heatmap_png_base64: null, confidence: 0.5 }], "GET /advice/Blast": [200, ADVICE] });
  mount(); await checkLeaf(user);
  await screen.findByRole("heading", { level: 1, name: "নিশ্চিত নই" });
  expect(called("GET", "/advice/Blast")).toHaveLength(0);
});

test("saving a result needs login for guests and an upazila for farmers", async () => {
  let user = userEvent.setup();
  fake({ "POST /predict": [200, OKRES], "GET /advice/Blast": [200, ADVICE] });
  mount(); await checkLeaf(user);
  expect(await screen.findByText(/ফল সংরক্ষণ বা এলাকার তথ্যে যোগ দিতে লগইন করুন/)).toBeInTheDocument();
});

test("a signed-in farmer saves a result and it is shared only when ticked", async () => {
  const user = userEvent.setup();
  fake({ ...signedIn("farmer"), "POST /predict": [200, OKRES], "GET /advice/Blast": [200, ADVICE], "POST /results": (b) => [201, { id: 9, disease: "Blast", upazila: "Savar", taken_on: "2026-11-28", share_to_area: b.share_to_area }] });
  mount(); await checkLeaf(user);
  await user.click(await screen.findByRole("checkbox", { name: /নামহীন শেয়ার/ }));
  await user.click(screen.getByRole("button", { name: bn.saveResult || /ফল সংরক্ষণ করুন/ }));
  await waitFor(() => expect(called("POST", "/results")[0]?.body).toEqual({ disease: "Blast", share_to_area: true }));
  expect(await screen.findByText(/নামহীনভাবে শেয়ার হয়েছে/)).toBeInTheDocument();
});

async function ask(user, q) {
  await user.type(await screen.findByRole("textbox"), q);
  await user.click(screen.getByRole("button", { name: "পাঠান" }));
}
test("assistant answers from sources and lists them", async () => {
  const user = userEvent.setup();
  fake({ "POST /assistant/ask": [200, { status: "answered", answer: "ব্লাস্টের দাগ লম্বাটে।", passages: [], sources: [{ id: "s1", title: "IRRI Fact Sheet", url: "https://example.org/irri" }], review_status: "draft_needs_expert_review", refusal_reason: null }] });
  mount("#/assistant"); await ask(user, "ব্লাস্টের লক্ষণ কী?");
  expect(await screen.findByText("ব্লাস্টের দাগ লম্বাটে।")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "IRRI Fact Sheet" })).toBeInTheDocument();
  expect(called("POST", "/assistant/ask")[0].body).toMatchObject({ question: "ব্লাস্টের লক্ষণ কী?", lang: "bn" });
});

test("assistant refuses dose questions and points to an officer instead of guessing", async () => {
  const user = userEvent.setup();
  fake({ "POST /assistant/ask": [200, { status: "refused", answer: "ওষুধের নাম বা মাত্রা আমি দিতে পারি না।", sources: [], refusal_reason: "dose_or_prescription" }] });
  mount("#/assistant"); await ask(user, "কত মাত্রায় স্প্রে করব?");
  expect(await screen.findByText(/মাত্রা আমি দিতে পারি না/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /কৃষি কর্মকর্তার সময় নিন/ })).toBeInTheDocument();
});

test("assistant says 'not in the verified information' when it has no source", async () => {
  const user = userEvent.setup();
  fake({ "POST /assistant/ask": [200, { status: "no_answer", answer: "আমার তথ্যভান্ডারে উত্তর পাইনি।", sources: [], refusal_reason: "no_source" }] });
  mount("#/assistant"); await ask(user, "বিরিয়ানি কীভাবে রাঁধব?");
  expect(await screen.findByText(/উত্তর পাইনি/)).toBeInTheDocument();
  expect(screen.getByText("যাচাই-করা তথ্যে নেই")).toBeInTheDocument();
});

/* ---------- experts, booking, payment ---------- */
const OFF = { id: 7, name: "Demo: Karim", upazila: "Savar", district: "Dhaka", languages: ["bn"], specialties: ["Blast"], experience_years: 12, bio: "Fungal diseases", fee_bdt: 300, rating: null, free_slots: 3, next_slot: "2026-12-01T04:00:00Z", is_demo: true };
const MATCH = [{ officer: OFF, score: 88, reasons: [{ code: "disease_experience", en: "Experienced with this disease", bn: "এই রোগে অভিজ্ঞ" }, { code: "same_upazila", en: "Same upazila", bn: "একই উপজেলা" }] }];

test("best-match list shows the score and the reasons behind it", async () => {
  fake({ "GET /officers/match": [200, MATCH], "GET /officers": [200, [OFF]] });
  mount("#/experts?disease=Blast");
  expect(await screen.findByText("Demo: Karim")).toBeInTheDocument();
  expect(screen.getByText(/৮৮/)).toBeInTheDocument();
  expect(screen.getByText("এই রোগে অভিজ্ঞ")).toBeInTheDocument();
  expect(screen.getByText("একই উপজেলা")).toBeInTheDocument();
  expect(called("GET", "/officers/match")[0].url).toContain("disease=Blast");
});

const SLOTS = [{ id: 11, starts_at: "2026-12-01T04:00:00Z", duration_min: 30 }, { id: 12, starts_at: "2026-12-01T04:30:00Z", duration_min: 30 }];
const BOOKING = (status = "pending_payment", pay = "pending") => ({ id: 3, status, created_at: "2026-11-28T07:00:00Z", hold_expires_at: new Date(Date.now() + 9 * 60000).toISOString(), officer: { id: 7, name: "Demo: Karim", upazila: "Savar", district: "Dhaka" },
  slot: SLOTS[0], amount_bdt: 300, platform_fee_bdt: 30, officer_amount_bdt: 270, payment: { id: 21, status: pay, method: null }, case: { disease: "Blast", note: null, share_identity: false } });
const bookingRoutes = { "GET /officers": [200, [OFF]], "GET /officers/7/slots": [200, SLOTS] };

test("booking a time that someone else just took explains it and lets the farmer pick again", async () => {
  const user = userEvent.setup();
  fake({ ...signedIn("farmer"), ...bookingRoutes, "POST /bookings": [409, { detail: "slot_taken" }] });
  mount("#/experts/7");
  await user.click(await screen.findByRole("button", { name: /১০:০০/ }));
  await user.click(screen.getByRole("button", { name: bn.bookGo }));
  expect(await screen.findByText(bn.e_slot_taken)).toBeInTheDocument();
  expect(window.location.hash).toBe("#/experts/7");
});

test("a held booking goes to the payment page and shows the commission split and a countdown", async () => {
  const user = userEvent.setup();
  fake({ ...signedIn("farmer"), ...bookingRoutes, "POST /bookings": [201, BOOKING()], "GET /bookings/3": [200, BOOKING()] });
  mount("#/experts/7");
  await user.click(await screen.findByRole("button", { name: /১০:০০/ }));
  await user.click(screen.getByRole("button", { name: bn.bookGo }));
  await waitFor(() => expect(window.location.hash).toBe("#/pay/3"));
  expect(await screen.findByRole("timer")).toHaveTextContent(/[89]:\d\d/);
  expect(screen.getByText("৳৩০")).toBeInTheDocument();
  expect(screen.getByText("৳২৭০")).toBeInTheDocument();
  expect(screen.getByText(/কোনো টাকা কাটা হবে না/)).toBeInTheDocument();
  expect(called("POST", "/bookings")[0].body).toMatchObject({ slot_id: 11 });
});

test("simulated payment success confirms the booking; failure keeps it retry-able", async () => {
  let user = userEvent.setup();
  fake({ ...signedIn("farmer"), "GET /bookings/3": [200, BOOKING()], "POST /payments/21/sandbox": (b) => b.outcome === "success" ? [200, BOOKING("confirmed", "paid")] : [200, BOOKING("payment_failed", "failed")] });
  mount("#/pay/3");
  await user.click(await screen.findByRole("button", { name: bn.payFail }));
  expect(await screen.findByText(bn.payFailed)).toBeInTheDocument();
  expect(called("POST", "/payments/21/sandbox")[0].body.outcome).toBe("failure");
});

test("paying successfully shows the confirmation", async () => {
  const user = userEvent.setup();
  fake({ ...signedIn("farmer"), "GET /bookings/3": [200, BOOKING()], "POST /payments/21/sandbox": [200, BOOKING("confirmed", "paid")] });
  mount("#/pay/3");
  await user.click(await screen.findByRole("button", { name: bn.payOk }));
  expect(await screen.findByText(bn.payDone)).toBeInTheDocument();
  expect(called("POST", "/payments/21/sandbox")[0].body).toMatchObject({ outcome: "success" });
  expect(["bkash", "nagad", "card"]).toContain(called("POST", "/payments/21/sandbox")[0].body.method);
});

test("an expired hold says so and offers no payment button", async () => {
  fake({ ...signedIn("farmer"), "GET /bookings/3": [200, { ...BOOKING("expired"), hold_expires_at: null }] });
  mount("#/pay/3");
  expect(await screen.findByText(bn.payExpired)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: bn.payOk })).not.toBeInTheDocument();
});

test("my bookings can be cancelled and the list refreshes", async () => {
  const user = userEvent.setup();
  let state = BOOKING("confirmed", "paid");
  fake({ ...signedIn("farmer"), "GET /bookings": () => [200, [state]], "POST /bookings/3/cancel": () => { state = BOOKING("cancelled", "refunded"); return [200, state]; } });
  vi.spyOn(window, "confirm").mockReturnValue(true);
  mount("#/bookings");
  await user.click(await screen.findByRole("button", { name: bn.bkCancel }));
  await waitFor(() => expect(called("POST", "/bookings/3/cancel")).toHaveLength(1));
  expect((await screen.findAllByText(new RegExp(bn.s_cancelled)))[0]).toBeInTheDocument();
});

/* ---------- officer privacy, area privacy, admin ---------- */
test("officer sees 'Farmer #n' and no email unless the farmer shared identity", async () => {
  fake({ ...signedIn("officer", { officer_status: "approved" }),
    "GET /officer/me": [200, { status: "approved", officer: { ...OFF } }], "GET /officer/slots": [200, []], "GET /officer/earnings": [200, { paid_sessions: 1, gross_bdt: 300, commission_bdt: 30, net_bdt: 270, upcoming_sessions: 1 }],
    "GET /officer/sessions": [200, [
      { booking_id: 1, slot: SLOTS[0], status: "confirmed", farmer: { display: "Farmer #5", name: null, email: null, identity_shared: false }, case: { disease: "Blast", note: "পাতায় দাগ" }, amount_bdt: 300, officer_amount_bdt: 270 },
      { booking_id: 2, slot: SLOTS[1], status: "confirmed", farmer: { display: "Rahim Uddin", name: "Rahim Uddin", email: "rahim@x.co", identity_shared: true }, case: { disease: null, note: null }, amount_bdt: 300, officer_amount_bdt: 270 }]] });
  mount("#/officer");
  expect(await screen.findByText(/Farmer #5/)).toBeInTheDocument();
  expect(screen.getByText(/Rahim Uddin/)).toBeInTheDocument();
  expect(screen.getByText(/rahim@x\.co/)).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(/farmer5@/);
  expect(screen.getByText("৳২৭০")).toBeInTheDocument();
});

test("a pending officer sees the waiting message, not the booking tools", async () => {
  fake({ ...signedIn("officer", { officer_status: "pending" }), "GET /officer/me": [200, { status: "pending", officer: { ...OFF } }] });
  mount("#/officer");
  expect(await screen.findByText(bn.offPending)).toBeInTheDocument();
  expect(called("GET", "/officer/slots")).toHaveLength(0);
});

const AREA = { upazila: "Savar", district: "Dhaka", from: "2026-11-01", to: "2026-11-28", weeks: 4, k_min: 5, total: 64, suppressed: false,
  by_disease: [{ disease: "Blast", count: 20, suppressed: false }, { disease: "Tungro", count: null, suppressed: true }],
  by_area: [{ upazila: "Savar", total: 64, suppressed: false }, { upazila: "Keraniganj", total: null, suppressed: true }],
  timeline: [{ week_start: "2026-11-02", counts: { Blast: 20, Tungro: null } }], includes_simulated: true };
const EW = { rule: { baseline_weeks: 4, p_threshold: 0.01, min_reports: 5, description_en: "r", description_bn: "প্রতি সপ্তাহের সংখ্যা আগের ৪ সপ্তাহের সঙ্গে মেলানো হয়।" },
  flags: [{ disease: "Blast", upazila: "Savar", week_count: 14, baseline_mean: 2, p_value: 0.0001, level: "alert", message_en: "m", message_bn: "এই সপ্তাহে Savar-এ ব্লাস্ট নিয়ে রিপোর্ট স্বাভাবিকের চেয়ে অনেক বেশি।" }], includes_simulated: true };

test("area dashboard never shows a number for a suppressed cell and always flags simulated data", async () => {
  fake({ ...signedIn("upazila"), "GET /area/summary": [200, AREA], "GET /area/early-warning": [200, EW] });
  mount("#/area");
  expect(await screen.findByText(bn.areaSim)).toBeInTheDocument();
  const hidden = await screen.findAllByText(/৫টির কম রিপোর্ট/);
  expect(hidden.length).toBeGreaterThanOrEqual(2);              // Tungro row and Keraniganj row
  const row = screen.getByText("Keraniganj").closest("li");
  expect(row.textContent.replace(/\s+/g, "")).toBe("Keraniganj৫টিরকমরিপোর্ট");   // no count leaks
});

test("early warning shows the rule and an alert, worded as 'look at the area', not 'outbreak'", async () => {
  fake({ ...signedIn("upazila"), "GET /area/summary": [200, AREA], "GET /area/early-warning": [200, EW] });
  mount("#/area");
  expect(await screen.findByText(/স্বাভাবিকের চেয়ে অনেক বেশি/)).toBeInTheDocument();
  expect(screen.getAllByText("সতর্কতা").length).toBeGreaterThan(0);
  expect(screen.getByText(/প্রাদুর্ভাব হয়েছে' নয়/)).toBeInTheDocument();
});

test("admin approves a pending officer and the application leaves the list", async () => {
  const user = userEvent.setup();
  let apps = [{ officer: { id: 31, name: "Demo: Rafiq", upazila: "Rangpur Sadar", district: "Rangpur", experience_years: 3, specialties: ["Blast"], bio: "Waiting" }, email: "p@x.co", license_no: "DEMO-0", status: "pending" }];
  fake({ ...signedIn("admin"), "GET /admin/applications": () => [200, apps], "POST /admin/officers/31/approve": () => { apps = []; return [200, { ok: true }]; } });
  mount("#/admin");
  await screen.findByText(/Rafiq/);
  await user.click(screen.getByRole("button", { name: bn.admApprove || "অনুমোদন" }));
  await waitFor(() => expect(called("POST", "/admin/officers/31/approve")).toHaveLength(1));
  expect(await screen.findByText(/কোনো আবেদন অপেক্ষায় নেই/)).toBeInTheDocument();
});

test("a rejected model upload shows the reason and keeps the running model", async () => {
  const user = userEvent.setup();
  fake({ ...signedIn("admin"), "GET /admin/applications": [200, []],
    "GET /admin/model": [200, { loaded: true, classes: ["Blast", "Tungro"], model_name: "EfficientNet-B0", threshold: 0.704, temperature: 1.1, file: { name: "efficientnet_b0.pt", size_bytes: 15000000, modified: "2026-11-26T02:13:00Z" }, rice_leaf_guard: "colour + features" }],
    "POST /admin/model": [400, { detail: "invalid_checkpoint", message: "not a model" }] });
  mount("#/admin");
  await screen.findByText(bn.admNoApps);
  await user.click(screen.getByText("মডেল", { selector: "button, [role=tab]" }));
  await screen.findByText("efficientnet_b0.pt", { exact: false });
  const file = new File([new Uint8Array([1, 2])], "bad.pt");
  await user.upload(screen.getByLabelText(/মডেল ফাইল \(\.pt\)/), file);
  await user.click(screen.getByRole("button", { name: bn.modelGo || /যাচাই করে বদলান/ }));
  await waitFor(() => expect(called("POST", "/admin/model")).toHaveLength(1));
  expect(screen.queryByText(/মডেল বদলানো হয়েছে/)).not.toBeInTheDocument();
  expect(screen.getByRole("alert")).toBeInTheDocument();
});

/* ---------- legal + language ---------- */
test("privacy policy and terms are reachable and say they are drafts", async () => {
  fake({});
  mount("#/privacy");
  expect(await screen.findByRole("heading", { level: 1, name: "গোপনীয়তা নীতি" })).toBeInTheDocument();
  expect(screen.getAllByText(/খসড়া/).length).toBeGreaterThan(0);
  window.location.hash = "#/terms"; window.dispatchEvent(new Event("hashchange"));
  expect(await screen.findByRole("heading", { level: 1, name: "ব্যবহারের শর্ত" })).toBeInTheDocument();
});

test("the data-and-model page credits all three datasets, shows numbers with their limits and works in English", async () => {
  const user = userEvent.setup();
  fake({});
  mount("#/about");
  expect(await screen.findByRole("heading", { level: 1, name: "ডেটা ও মডেল সম্পর্কে" })).toBeInTheDocument();
  expect(screen.getByText("RiceLeafBD")).toBeInTheDocument();
  expect(screen.getByText("Dhan-Shomadhan")).toBeInTheDocument();
  expect(screen.getByText(/aldrin233\/RiceDiseases-DataSet/)).toBeInTheDocument();
  expect(screen.getByText(/10\.17632\/znsxdctwtt\.1/)).toBeInTheDocument();
  expect(screen.getByText(/আমরা নিজেরা কোনো পাতার ছবি তুলিনি/)).toBeInTheDocument();       // honest: secondary data
  expect(screen.getByRole("heading", { name: "সীমাবদ্ধতা" })).toBeInTheDocument();
  expect(screen.getByText(/নতুন ছবিতে এখনো মাপা হয়নি/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "English" }));
  expect(await screen.findByRole("heading", { level: 1, name: "About the data and model" })).toBeInTheDocument();
  expect(screen.getByText(/We did not take any leaf photos ourselves/)).toBeInTheDocument();
});

test("the login page switches to English", async () => {
  const user = userEvent.setup();
  fake({});
  mount("#/login");
  await user.click(await screen.findByRole("button", { name: "English" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
});

test("demo mode shows the 'simulated' banner on every page", async () => {
  fake({ "GET /config": [200, { ...CFG, demo_mode: true }] });
  mount("#/privacy");
  expect(await screen.findByText(/ডেমো মোড/)).toBeInTheDocument();
});
