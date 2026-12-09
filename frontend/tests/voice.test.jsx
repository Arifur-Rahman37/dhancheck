import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "../src/App";
import Result from "../src/screens/Result";
import { AuthProvider } from "../src/auth";
import { ConfigProvider } from "../src/config";
import { DICT, DISEASE_NAMES, LangProvider } from "../src/i18n";
import { adviceSpeech, answerSpeech, chunkText, resultSpeech } from "../src/voice";

const T = DICT.bn;
const name = (k) => DISEASE_NAMES[k].bn;

/* ---------- fake browser speech (jsdom has neither) ---------- */
class FakeRecognition {
  static instances = [];
  constructor() { FakeRecognition.instances.push(this); this.started = false; }
  start() { this.started = true; }
  stop() { this.onend?.(); }
  abort() {}
  say(text) { act(() => { this.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal: true })] }); this.onend(); }); }
  fail(code) { act(() => { this.onerror({ error: code }); this.onend(); }); }
}
const spoken = [];
function installSpeech({ voices = [{ lang: "bn-BD", name: "Bangla" }], listen = true, speak = true } = {}) {
  FakeRecognition.instances = []; spoken.length = 0;
  if (listen) window.SpeechRecognition = FakeRecognition;
  if (speak) {
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    window.speechSynthesis = { speak: (u) => spoken.push(u), cancel: () => {}, getVoices: () => voices, addEventListener() {}, removeEventListener() {} };
  }
}
afterEach(() => { delete window.SpeechRecognition; delete window.webkitSpeechRecognition; delete window.speechSynthesis; delete window.SpeechSynthesisUtterance; window.location.hash = ""; });

const ANSWER = { answered: true, passages: [{ id: "p1", text: "ব্লাস্টে পাতায় চোখের মতো দাগ পড়ে।" }], sources: [{ id: "s1", title: "BRRI" }], refusal_reason: null };
const REFUSAL = { answered: false, refusal_reason: "dose_or_prescription", answer: "ওষুধ বা মাত্রা এখানে বলা হয় না।", sources: [], passages: [] };
function fakeBackend(reply) {
  const asked = [];
  global.fetch = vi.fn(async (url, opts = {}) => {
    const path = String(url).replace(/^.*?\/api/, "").split("?")[0];
    if (path === "/config") return { ok: true, status: 200, json: async () => ({ demo_mode: false, diseases: [], upazilas: [] }) };
    if (path === "/assistant/ask") { asked.push(JSON.parse(opts.body)); return { ok: true, status: 200, json: async () => (typeof reply === "function" ? reply(JSON.parse(opts.body)) : reply) }; }
    return { ok: false, status: 404, json: async () => ({ detail: "not_found" }) };
  });
  return asked;
}
const mountAssistant = () => { window.location.hash = "#/assistant"; return render(<LangProvider><ConfigProvider><AuthProvider><App /></AuthProvider></ConfigProvider></LangProvider>); };

/* ---------- pure text helpers ---------- */
test("long text is cut into short pieces on sentence ends, nothing lost", () => {
  const text = Array.from({ length: 12 }, (_, i) => `এটি ${i} নম্বর বাক্য, যথেষ্ট লম্বা করে লেখা হয়েছে।`).join(" ");
  const parts = chunkText(text, 120);
  expect(parts.length).toBeGreaterThan(2);
  expect(parts.every((p) => p.length <= 120)).toBe(true);
  expect(parts.join(" ").replace(/\s/g, "")).toBe(text.replace(/\s/g, ""));
  expect(chunkText("")).toEqual([]);
  expect(chunkText("a ".repeat(300), 50).every((p) => p.length <= 50)).toBe(true);
});

test("a confident result is read with the name, Bangla digits and the no-dose reminder", () => {
  const s = resultSpeech({ status: "ok", label: "Blast", confidence: 0.97 }, { t: T, lang: "bn", name });
  expect(s).toContain("ব্লাস্ট");
  expect(s).toContain("৯৭ শতাংশ নিশ্চিত");
  expect(s).toContain("কীটনাশক বা মাত্রার পরামর্শ এখানে দেওয়া হয় না");
});

test("a not-sure result is read as not sure and never names a disease", () => {
  const s = resultSpeech({ status: "not_sure", label: null, closest_class: "Tungro", confidence: 0.55 }, { t: T, lang: "bn", name });
  expect(s).toMatch(/^নিশ্চিত নই/);
  expect(s).not.toContain("টুংরো");
  expect(resultSpeech({ status: "bad_photo", quality: { issues: ["blurry"] } }, { t: T, lang: "bn", name })).toContain("ঝাপসা");
});

test("an answer is read as copied; a refusal is read as the refusal only", () => {
  expect(answerSpeech(ANSWER, T)).toContain("চোখের মতো দাগ");
  expect(answerSpeech(ANSWER, T)).toContain("উৎস পর্দায় দেখুন");
  expect(answerSpeech(REFUSAL, T)).toBe(REFUSAL.answer);
  expect(adviceSpeech({ summary: "সারাংশ।", actions: [{ text: "ক" }, { text: "খ" }], see_officer_if: ["অফিসার"] }, T)).toContain("অফিসার");
});

/* ---------- assistant screen ---------- */
test("microphone: the spoken question is sent and its answer shown", async () => {
  installSpeech({ speak: false });
  const asked = fakeBackend(ANSWER); const user = userEvent.setup(); mountAssistant();
  await user.click(await screen.findByRole("button", { name: T.micAria }));
  expect(FakeRecognition.instances[0].started).toBe(true);
  expect(FakeRecognition.instances[0].lang).toBe("bn-BD");
  FakeRecognition.instances[0].say("ব্লাস্ট রোগের লক্ষণ কী");
  expect(await screen.findByText(ANSWER.passages[0].text)).toBeInTheDocument();
  expect(asked[0]).toMatchObject({ question: "ব্লাস্ট রোগের লক্ষণ কী", lang: "bn" });
  expect(screen.getByText(T.micPrivacy)).toBeInTheDocument();
});

test("voice conversation: answer is read aloud, then the microphone opens again", async () => {
  installSpeech();
  fakeBackend(ANSWER); const user = userEvent.setup(); mountAssistant();
  await user.click(await screen.findByRole("checkbox", { name: new RegExp(T.voiceMode) }));
  expect(FakeRecognition.instances).toHaveLength(1);                       // it starts listening at once
  FakeRecognition.instances[0].say("টুংরো কীভাবে ছড়ায়");
  await waitFor(() => expect(spoken.length).toBeGreaterThan(0));
  expect(spoken.map((u) => u.text).join(" ")).toContain("চোখের মতো দাগ");
  expect(spoken.every((u) => u.lang === "bn-BD")).toBe(true);
  expect(FakeRecognition.instances).toHaveLength(1);                       // not yet: it is still speaking
  act(() => { spoken[spoken.length - 1].onend(); });                      // speech finished
  await waitFor(() => expect(FakeRecognition.instances).toHaveLength(2));
  expect(FakeRecognition.instances[1].started).toBe(true);
});

test("a refused dose question is read as the refusal, with no passages", async () => {
  installSpeech();
  fakeBackend(REFUSAL); const user = userEvent.setup(); mountAssistant();
  await user.click(await screen.findByRole("button", { name: T.micAria }));
  FakeRecognition.instances[0].say("কত মিলি কীটনাশক দেব");
  expect(await screen.findAllByText(REFUSAL.answer)).not.toHaveLength(0);
  await user.click((await screen.findAllByRole("button", { name: T.speakBtn }))[0]);
  expect(spoken.map((u) => u.text).join(" ")).toBe(REFUSAL.answer);
});

test("microphone errors are explained, and they end the voice conversation", async () => {
  installSpeech();
  fakeBackend(ANSWER); const user = userEvent.setup(); mountAssistant();
  await user.click(await screen.findByRole("checkbox", { name: new RegExp(T.voiceMode) }));
  FakeRecognition.instances[0].fail("not-allowed");
  expect(await screen.findByRole("alert")).toHaveTextContent(T.micErr_denied);
  expect(screen.getByRole("checkbox", { name: new RegExp(T.voiceMode) })).not.toBeChecked();
});

test("no Bangla voice on the phone: it says so and does not try to speak Bangla", async () => {
  installSpeech({ voices: [{ lang: "en-US", name: "English" }] });
  fakeBackend(ANSWER); const user = userEvent.setup(); mountAssistant();
  expect(await screen.findByText(T.voiceNoVoice)).toBeInTheDocument();
  expect(screen.queryByRole("checkbox", { name: new RegExp(T.voiceMode) })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: T.micAria }));     // typing/mic input still works
  FakeRecognition.instances[0].say("ব্লাস্ট কী");
  expect(await screen.findByText(ANSWER.passages[0].text)).toBeInTheDocument();
  expect(spoken).toHaveLength(0);
});

test("a browser without speech support keeps the typed assistant and says why", async () => {
  fakeBackend(ANSWER); mountAssistant();
  expect(await screen.findByText(T.micUnsupported)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: T.micAria })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: T.asstSend })).toBeInTheDocument();
});

/* ---------- result screen ---------- */
const OK = { status: "ok", label: "Blast", label_name: { en: "Rice blast", bn: "ব্লাস্ট" }, closest_class: "Blast", confidence: 0.97, quality: { issues: [] },
  probabilities: { Blast: 0.97, Tungro: 0.03 }, heatmap_png_base64: null, disclaimer: { en: "x", bn: "এটি শুধু সহায়তা।" } };
const NOT_SURE = { ...OK, status: "not_sure", label: null, confidence: 0.5, closest_class: "Tungro" };
const renderResult = (r) => render(<LangProvider><AuthProvider><Result result={r} previewUrl="blob:x" onAgain={() => {}} /></AuthProvider></LangProvider>);

test("the result can be read aloud on request, and not before", async () => {
  installSpeech(); global.fetch = vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }));
  const user = userEvent.setup(); renderResult(OK);
  expect(spoken).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: T.speakBtn }));
  expect(spoken.map((u) => u.text).join(" ")).toContain("ব্লাস্ট");
});

test("automatic reading is off by default, can be switched on, and then reads the not-sure result", async () => {
  installSpeech(); global.fetch = vi.fn(async () => ({ ok: false, status: 404, json: async () => ({}) }));
  const user = userEvent.setup(); renderResult(NOT_SURE);
  const box = screen.getByRole("checkbox", { name: T.autoRead });
  expect(box).not.toBeChecked(); expect(spoken).toHaveLength(0);
  await user.click(box);
  expect(spoken).toHaveLength(0);                                         // switching it on does not start speaking by itself
  expect(localStorage.getItem("dhancheck.autoread")).toBe("1");
  renderResult(NOT_SURE);                                                 // next time a result opens, it reads
  await waitFor(() => expect(spoken.length).toBeGreaterThan(0));
  expect(spoken[0].text).toMatch(/^নিশ্চিত নই/);
  expect(spoken.map((u) => u.text).join(" ")).not.toContain("টুংরো");
});
