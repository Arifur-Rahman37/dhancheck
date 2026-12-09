import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "../src/App";
import Result from "../src/screens/Result";
import { AuthProvider } from "../src/auth";
import { ConfigProvider } from "../src/config";
import { DICT, LangProvider } from "../src/i18n";
import { setToken } from "../src/api";

const T = DICT.bn;
const CFG = { demo_mode: false, commission_rate: 0.1, hold_minutes: 10, k_min: 5, slot_minutes: 30, payment_mode: "simulated", diseases: ["Blast", "Tungro"], upazilas: [{ district: "Dhaka", upazila: "Savar" }] };
const U = (role, extra = {}) => ({ id: 1, name: "Test", email: role + "@x.test", role, upazila: "Savar", district: "Dhaka", language: "bn", share_default: false, is_demo: true, officer_status: role === "officer" ? "approved" : null, ...extra });

let calls;
function fake(routes) {
  calls = [];
  global.fetch = vi.fn(async (url, opts = {}) => {
    const u = String(url).replace(/^.*?\/api/, "");
    const path = u.split("?")[0];
    const method = (opts.method || "GET").toUpperCase();
    const raw = opts.body;
    calls.push({ method, path, body: typeof raw === "string" ? JSON.parse(raw) : raw });
    let hit = routes[`${method} ${path}`];
    if (hit === undefined) hit = path === "/config" ? [200, CFG] : [404, { detail: "not_found" }];
    if (typeof hit === "function") hit = hit(typeof raw === "string" ? JSON.parse(raw) : raw);
    const [status, data] = hit;
    return { ok: status < 400, status, json: async () => data, blob: async () => new Blob(["x"], { type: "image/jpeg" }) };
  });
}
const signedIn = (role) => { setToken("tok"); return { "GET /me": [200, U(role)] }; };
const called = (m, p) => calls.filter((c) => c.method === m && c.path === p);
const wrap = (ui) => render(<LangProvider><ConfigProvider><AuthProvider>{ui}</AuthProvider></ConfigProvider></LangProvider>);
const mount = (hash) => { window.location.hash = hash; return wrap(<App />); };

beforeEach(() => { URL.createObjectURL = vi.fn(() => "blob:mock"); URL.revokeObjectURL = vi.fn(); });
afterEach(() => { setToken(null); window.location.hash = ""; });

const OK = { status: "ok", label: "Blast", closest_class: "Blast", confidence: 0.97, quality: { issues: [] }, probabilities: { Blast: 0.97, Tungro: 0.03 }, heatmap_png_base64: null };
const photo = new File(["x"], "leaf.jpg", { type: "image/jpeg" });
const renderResult = (r, p = photo) => wrap(<Result result={r} previewUrl="blob:x" photo={p} onAgain={() => {}} />);

/* ---------- farmer: result screen ---------- */
test("a signed-in farmer can give the photo only after ticking consent, and the file is sent with consent=true", async () => {
  fake({ ...signedIn("farmer"), "POST /contributions": [201, { id: 7, status: "pending", expert_label: null, taken_on: "2026-12-05" }] });
  const user = userEvent.setup(); renderResult(OK);
  const give = await screen.findByRole("button", { name: T.conGive });
  expect(give).toBeDisabled();
  expect(called("POST", "/contributions")).toHaveLength(0);                        // nothing sent before consent
  await user.click(screen.getByRole("checkbox", { name: new RegExp(T.conConsent) }));
  await user.click(give);
  const sent = called("POST", "/contributions")[0].body;
  expect(sent.get("consent")).toBe("true");
  expect(sent.get("file")).toBeInstanceOf(File);
  expect(await screen.findByText(new RegExp(T.conDone))).toBeInTheDocument();
});

test("server refusals are explained (blurry photo, already given)", async () => {
  fake({ ...signedIn("farmer"), "POST /contributions": [422, { detail: "bad_photo" }] });
  const user = userEvent.setup(); renderResult(OK);
  await user.click(await screen.findByRole("checkbox", { name: new RegExp(T.conConsent) }));
  await user.click(screen.getByRole("button", { name: T.conGive }));
  expect(await screen.findByRole("alert")).toHaveTextContent(T.e_bad_photo);
});

test("the card is not shown to visitors, officers, for bad photos, or without a photo", async () => {
  fake({});                                                                          // not signed in
  const a = renderResult(OK);
  await screen.findByText(/ব্লাস্ট/);
  expect(screen.queryByText(T.conTitle)).not.toBeInTheDocument(); a.unmount();
  fake(signedIn("officer"));
  const b = renderResult(OK);
  await waitFor(() => expect(called("GET", "/me")).toHaveLength(1));
  expect(screen.queryByText(T.conTitle)).not.toBeInTheDocument(); b.unmount();
  fake(signedIn("farmer"));
  const c = renderResult({ ...OK, status: "bad_photo", quality: { issues: ["blurry"] } });
  await waitFor(() => expect(called("GET", "/me")).toHaveLength(1));
  expect(screen.queryByText(T.conTitle)).not.toBeInTheDocument(); c.unmount();
  fake(signedIn("farmer"));
  renderResult(OK, null);
  await waitFor(() => expect(called("GET", "/me")).toHaveLength(1));
  expect(screen.queryByText(T.conTitle)).not.toBeInTheDocument();
});

test("a not-rice-leaf photo can also be given (it tests the leaf guard)", async () => {
  fake(signedIn("farmer"));
  renderResult({ ...OK, status: "not_rice_leaf", label: null, probabilities: null, confidence: null });
  expect(await screen.findByText(T.conTitle)).toBeInTheDocument();
});

/* ---------- farmer: saved page ---------- */
test("the saved page lists given photos with their status, and each can be withdrawn", async () => {
  let list = [{ id: 1, taken_on: "2026-12-01", status: "final", expert_label: "Blast" }, { id: 2, taken_on: "2026-12-02", status: "pending", expert_label: null }];
  fake({ ...signedIn("farmer"), "GET /results": [200, []], "GET /contributions": () => [200, list],
    "DELETE /contributions/2": () => { list = list.filter((x) => x.id !== 2); return [200, null]; } });
  const user = userEvent.setup(); mount("#/saved");
  const section = await screen.findByRole("region", { name: T.conListTitle });
  expect(within(section).getByText(/বিশেষজ্ঞ লেবেল: ব্লাস্ট/)).toBeInTheDocument();
  expect(within(section).getByText(T.conSt_pending)).toBeInTheDocument();
  expect(within(section).getByText(T.conListNote)).toBeInTheDocument();
  await user.click(within(section).getAllByRole("button", { name: T.del })[1]);
  await waitFor(() => expect(called("DELETE", "/contributions/2")).toHaveLength(1));
  await waitFor(() => expect(within(section).queryByText(T.conSt_pending)).not.toBeInTheDocument());
});

/* ---------- officer: blind review ---------- */
const QUEUE = { waiting: 2, labelled_by_me: 5, labels: ["Blast", "Tungro", "Normal_Leaf", "Other_Disease", "Not_Rice", "Unreadable"], items: [{ id: 41, taken_on: "2026-12-04", upazila: "Savar" }, { id: 42, taken_on: "2026-12-04", upazila: "Savar" }] };
const OFFICER_ME = { status: "approved", officer: { id: 3, name: "Demo", upazila: "Savar", district: "Dhaka" } };

test("an officer sees the photo, not the model's answer, and sends a label with a confidence", async () => {
  fake({ ...signedIn("officer"), "GET /officer/me": [200, OFFICER_ME], "GET /officer/slots": [200, []], "GET /officer/sessions": [200, []], "GET /officer/earnings": [200, null],
    "GET /officer/review-queue": [200, QUEUE], "GET /officer/review/41/photo": [200, null], "POST /officer/review/41": [201, { status: "pending" }] });
  const user = userEvent.setup(); mount("#/officer");
  const panel = await screen.findByRole("region", { name: T.revTitle });
  expect(await within(panel).findByAltText(T.revPhotoAlt)).toBeInTheDocument();
  expect(called("GET", "/officer/review/41/photo")).toHaveLength(1);
  expect(within(panel).getByText(T.revIntro)).toBeInTheDocument();
  expect(within(panel).queryByText(/১০০%|৯৭%/)).not.toBeInTheDocument();             // no model confidence anywhere in the panel
  const send = within(panel).getByRole("button", { name: T.revSend });
  expect(send).toBeDisabled();                                                       // a label must be chosen first
  await user.click(within(panel).getByRole("radio", { name: T.revLabel_Not_Rice }));
  await user.click(within(panel).getByRole("radio", { name: T.revConf_sure }));
  await user.type(within(panel).getByLabelText(T.revNote), "ফল দেখা যায় না");
  await user.click(send);
  await waitFor(() => expect(called("POST", "/officer/review/41")).toHaveLength(1));
  expect(called("POST", "/officer/review/41")[0].body).toEqual({ label: "Not_Rice", confidence: "sure", note: "ফল দেখা যায় না" });
  expect(await within(panel).findByText(T.revSaved)).toBeInTheDocument();
});

test("an empty review queue says so", async () => {
  fake({ ...signedIn("officer"), "GET /officer/me": [200, OFFICER_ME], "GET /officer/slots": [200, []], "GET /officer/sessions": [200, []], "GET /officer/earnings": [200, null],
    "GET /officer/review-queue": [200, { ...QUEUE, waiting: 0, items: [] }] });
  mount("#/officer");
  expect(await screen.findByText(T.revNone)).toBeInTheDocument();
});

/* ---------- admin: field data ---------- */
const SUMMARY = { total: 12, by_status: { final: 8, pending: 2, disputed: 2 }, by_label: { Blast: 5, Not_Rice: 3 }, officers_labelling: 3,
  agreement: { double_labelled: 10, agree: 8, percent: 80, kappa_first_two_labels: 0.74 },
  model_vs_experts: { n: 8, answered: 4, answered_ci: [0.22, 0.78], right_when_answered: 3, right_when_answered_ci: [0.3, 0.95], confident_wrong: 1, not_sure: 3, guard_flagged_not_leaf: 1, guard_agreed_by_experts: 1 } };

test("admin field data shows counts, agreement and model-vs-expert numbers, and warns that few photos prove little", async () => {
  fake({ ...signedIn("admin"), "GET /admin/contributions/summary": [200, SUMMARY] });
  const user = userEvent.setup(); mount("#/admin");
  await user.click(await screen.findByRole("tab", { name: T.tabField }));
  expect(await screen.findByText(T.fdNote)).toBeInTheDocument();
  expect(screen.getByText(/৮০%.*৮ \/ ১০ ছবিতে.*০\.৭৪/)).toBeInTheDocument();
  expect(screen.getByText(/৩ \/ ৪ \(৩০%–৯৫%\)/)).toBeInTheDocument();
  expect(screen.getByText(T.fdTooFew)).toBeInTheDocument();                           // 8 photos: not enough
});

test("export downloads the zip; with no final labels it is disabled", async () => {
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  fake({ ...signedIn("admin"), "GET /admin/contributions/summary": [200, SUMMARY], "GET /admin/contributions/export": [200, null] });
  const user = userEvent.setup(); mount("#/admin");
  await user.click(await screen.findByRole("tab", { name: T.tabField }));
  await user.click(await screen.findByRole("button", { name: T.fdExport }));
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect(called("GET", "/admin/contributions/export")).toHaveLength(1);
  expect(screen.getByText(T.fdExportNote)).toBeInTheDocument();
  click.mockRestore();
});

test("admin field data with no photos yet", async () => {
  fake({ ...signedIn("admin"), "GET /admin/contributions/summary": [200, { ...SUMMARY, total: 0, by_status: {}, by_label: {}, officers_labelling: 0,
    agreement: { double_labelled: 0, agree: 0, percent: null, kappa_first_two_labels: null },
    model_vs_experts: { n: 0, answered: 0, answered_ci: null, right_when_answered: 0, right_when_answered_ci: null, confident_wrong: 0, not_sure: 0, guard_flagged_not_leaf: 0, guard_agreed_by_experts: 0 } }] });
  const user = userEvent.setup(); mount("#/admin");
  await user.click(await screen.findByRole("tab", { name: T.tabField }));
  expect(await screen.findByRole("button", { name: T.fdExport })).toBeDisabled();
  expect(screen.getByText(T.fdExportNone)).toBeInTheDocument();
});
