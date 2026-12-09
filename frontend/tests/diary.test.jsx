import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "../src/App";
import History from "../src/screens/History";
import { LangProvider } from "../src/i18n";
import { addHistory, insights, loadHistory, plotsOf, tagHistory } from "../src/history";

vi.mock("../src/image.js", () => ({ prepareImage: async (f) => f }));

const DAY = 86400000;
const NOW = Date.UTC(2026, 11, 6, 6, 0, 0);
const e = (daysAgo, extra) => ({ t: NOW - daysAgo * DAY, status: "ok", label: "Blast", nameBn: "ব্লাস্ট", nameEn: "Rice blast", conf: 0.9, plot: "North", ...extra });
const healthy = (d, x) => e(d, { label: "Normal_Leaf", nameBn: "সুস্থ পাতা", nameEn: "Healthy leaf", ...x });

describe("diary rules (counting only)", () => {
  test("tagHistory names one check, trims, and an empty name removes the plot", () => {
    const list = addHistory({ status: "ok", label: "Blast", conf: 0.9 });
    const out = tagHistory(list[0].t, "  North   plot ");
    expect(out[0].plot).toBe("North plot");
    expect(loadHistory()[0].plot).toBe("North plot");
    expect(tagHistory(list[0].t, "   ")[0].plot).toBeUndefined();
  });

  test("tagHistory touches only the check with that timestamp and caps the name at 40 characters", () => {
    const a = addHistory({ status: "ok", label: "Blast", conf: 0.9 });
    localStorage.setItem("dhancheck.history.v1", JSON.stringify([{ ...a[0], t: 2 }, { ...a[0], t: 1 }]));
    const out = tagHistory(1, "x".repeat(60));
    expect(out.find((r) => r.t === 2).plot).toBeUndefined();
    expect(out.find((r) => r.t === 1).plot).toHaveLength(40);
  });

  test("plotsOf lists each plot once, newest first", () => {
    expect(plotsOf([e(0, { plot: "B" }), e(1, { plot: "A" }), e(2, { plot: "B" }), e(3, { plot: undefined })])).toEqual(["B", "A"]);
  });

  test("the same disease twice in a plot within 14 days gives a repeat note; a third plot is not mixed in", () => {
    const out = insights([e(1), e(5), e(2, { plot: "South" })], NOW);
    expect(out.filter((i) => i.type === "repeat")).toEqual([expect.objectContaining({ plot: "North", label: "Blast", count: 2 })]);
  });

  test("two checks more than 14 days apart are not a repeat", () => {
    expect(insights([e(1), e(16)], NOW).some((i) => i.type === "repeat")).toBe(false);
  });

  test("recheck only between 3 and 21 days after the newest disease result, and only if nothing newer exists", () => {
    expect(insights([e(2)], NOW).some((i) => i.type === "recheck")).toBe(false);
    expect(insights([e(3)], NOW).find((i) => i.type === "recheck")).toMatchObject({ plot: "North", days: 3 });
    expect(insights([e(21)], NOW).some((i) => i.type === "recheck")).toBe(true);
    expect(insights([e(22)], NOW).some((i) => i.type === "recheck")).toBe(false);
    expect(insights([healthy(0), e(6)], NOW).some((i) => i.type === "recheck")).toBe(false);
  });

  test("a 'not sure' result asks for a clearer photo, and never names a disease", () => {
    const out = insights([{ t: NOW - 4 * DAY, status: "not_sure", label: null, plot: "North" }], NOW);
    expect(out).toEqual([expect.objectContaining({ type: "recheckUnsure", plot: "North", days: 4 })]);
    expect(out[0].label).toBeFalsy();
  });

  test("two healthy checks in a row give the healthy note; one does not", () => {
    expect(insights([healthy(0), healthy(2)], NOW).some((i) => i.type === "healthy")).toBe(true);
    expect(insights([healthy(0), e(2)], NOW).some((i) => i.type === "healthy")).toBe(false);
    expect(insights([healthy(0)], NOW).some((i) => i.type === "healthy")).toBe(false);
  });

  test("confidence never changes the result: it is not severity", () => {
    const hi = insights([e(4, { conf: 0.99 })], NOW), lo = insights([e(4, { conf: 0.81 })], NOW);
    expect(hi).toEqual(lo);
  });

  test("checks with no plot make no insight; bad photos and not-rice-leaf are ignored", () => {
    expect(insights([e(5, { plot: undefined })], NOW)).toEqual([]);
    expect(insights([e(5, { status: "bad_photo", label: null }), e(6, { status: "not_rice_leaf", label: null })], NOW)).toEqual([]);
  });
});

describe("diary screens", () => {
  const mountApp = () => render(<LangProvider><App /></LangProvider>);
  const OK = { status: "ok", label: "Blast", closest_class: "Blast", confidence: 0.97, quality: { issues: [] }, advice: null, disclaimer: { en: "d", bn: "d" },
    probabilities: { Blast: 0.97, Tungro: 0.03 }, heatmap_png_base64: null };
  const NOT_LEAF = { ...OK, status: "not_rice_leaf", label: null, confidence: null, probabilities: null };
  const photo = new File([new Uint8Array([1, 2, 3])], "leaf.jpg", { type: "image/jpeg" });
  const run = async (user) => {
    await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
    await user.upload(screen.getByTestId("gallery-input"), photo);
    await user.click(screen.getByRole("button", { name: /পাতাটি পরীক্ষা করুন/ }));
  };
  beforeEach(() => { window.location.hash = ""; });

  test("after a check the farmer can name a plot; the name is kept on the phone and confirmed", async () => {
    const user = userEvent.setup();
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => OK });
    mountApp(); await run(user);
    await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" });
    const save = screen.getByRole("button", { name: "ডায়েরিতে রাখুন" });
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText("জমির নাম"), "উত্তরের জমি");
    await user.click(save);
    const note = await screen.findByText((_, el) => el?.getAttribute("role") === "status" && /ডায়েরিতে রাখা হয়েছে: উত্তরের জমি/.test(el.textContent));
    expect(note).toBeInTheDocument();
    expect(loadHistory()[0]).toMatchObject({ label: "Blast", plot: "উত্তরের জমি" });
    expect(screen.getByRole("button", { name: "ডায়েরিতে রাখুন" })).toBeDisabled();   // nothing new to save
  });

  test("the plot name never leaves the phone: no request carries it", async () => {
    const user = userEvent.setup();
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => OK });
    mountApp(); await run(user);
    await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" });
    await user.type(screen.getByLabelText("জমির নাম"), "SECRET-PLOT");
    await user.click(screen.getByRole("button", { name: "ডায়েরিতে রাখুন" }));
    for (const [, opts] of global.fetch.mock.calls) expect(JSON.stringify(opts || {})).not.toContain("SECRET-PLOT");
  });

  test("a photo that is not a rice leaf cannot be put in the diary", async () => {
    const user = userEvent.setup();
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => NOT_LEAF });
    mountApp(); await run(user);
    await screen.findByRole("heading", { level: 1, name: "এটি ধানের পাতার ছবি মনে হচ্ছে না" });
    expect(screen.queryByLabelText("জমির নাম")).not.toBeInTheDocument();
  });

  test("a second check offers the plot name used before", async () => {
    const user = userEvent.setup();
    addHistory({ status: "ok", label: "Blast", conf: 0.9, plot: "পূর্বের জমি" });
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => OK });
    mountApp(); await run(user);
    await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" });
    const list = document.querySelector("datalist");
    expect([...list.querySelectorAll("option")].map((o) => o.value)).toEqual(["পূর্বের জমি"]);
  });

  test("history groups checks by plot, shows the notes and the 'counts labels only' disclaimer", () => {
    const now = Date.now();
    const items = [
      { t: now - 1 * DAY, status: "ok", label: "Blast", nameBn: "ব্লাস্ট", nameEn: "Rice blast", conf: 0.9, plot: "North" },
      { t: now - 3 * DAY, status: "ok", label: "Blast", nameBn: "ব্লাস্ট", nameEn: "Rice blast", conf: 0.8, plot: "North" },
      { t: now - 2 * DAY, status: "ok", label: "Normal_Leaf", nameBn: "সুস্থ পাতা", nameEn: "Healthy leaf", conf: 0.9 },
    ];
    render(<LangProvider><History items={items} go={() => {}} onClear={() => {}} /></LangProvider>);
    const region = screen.getByRole("region", { name: "খেয়াল রাখুন" });
    expect(within(region).getByText(/North: ব্লাস্ট ২ বার/)).toBeInTheDocument();
    expect(within(region).getByText(/রোগ বাড়ছে না কমছে তা এটি বলে না/)).toBeInTheDocument();
    expect(within(region).getByRole("link", { name: "কর্মকর্তার সঙ্গে কথা বলুন" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "North" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "জমি ঠিক করা নেই" })).toBeInTheDocument();
  });

  test("history with no plot at all stays a flat list with no notes", () => {
    const items = [{ t: Date.now(), status: "ok", label: "Blast", nameBn: "ব্লাস্ট", nameEn: "Rice blast", conf: 0.9 }];
    render(<LangProvider><History items={items} go={() => {}} onClear={() => {}} /></LangProvider>);
    expect(screen.queryByRole("region", { name: "খেয়াল রাখুন" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2 })).not.toBeInTheDocument();
  });

  test("a recheck that is due puts a marker on the History tab, readable by screen readers", async () => {
    const old = { t: Date.now() - 5 * DAY, status: "ok", label: "Blast", nameBn: "ব্লাস্ট", nameEn: "Rice blast", conf: 0.9, plot: "North" };
    localStorage.setItem("dhancheck.history.v1", JSON.stringify([old]));
    global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
    mountApp();
    expect((await screen.findAllByText("আবার দেখার সময় হয়েছে")).length).toBeGreaterThan(0);
  });
});
