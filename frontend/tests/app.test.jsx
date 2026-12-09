import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "../src/App";
import { LangProvider } from "../src/i18n";

vi.mock("../src/image.js", () => ({ prepareImage: async (f) => f }));

const base = { disclaimer: { en: "Decision support only.", bn: "এটি শুধু সহায়তা।" }, advice: null,
  probabilities: { Blast: 0.97, Brown_Spot: 0.01, Bacterial_Leaf_Blight: 0.005, Narrow_Brown_Spot: 0.01, Normal_Leaf: 0.002, Sheath_Blight: 0.002, Tungro: 0.001 } };
const OK = { ...base, status: "ok", label: "Blast", label_name: { en: "Rice blast", bn: "ব্লাস্ট" }, closest_class: "Blast", confidence: 0.97,
  quality: { issues: [] }, heatmap_png_base64: "iVBORw0KGgo=" };
const NOT_SURE = { ...base, status: "not_sure", label: null, label_name: null, closest_class: "Tungro", confidence: 0.55, quality: { issues: [] }, heatmap_png_base64: null };
const BAD = { ...base, status: "bad_photo", label: null, confidence: null, probabilities: null, quality: { issues: ["blurry"] }, heatmap_png_base64: null };

const NOT_LEAF = { ...base, status: "not_rice_leaf", label: null, label_name: null, closest_class: null, confidence: null, probabilities: null, quality: { issues: [] }, heatmap_png_base64: null };

const mount = () => render(<LangProvider><App /></LangProvider>);
const mockApi = (body, status = 200) => { global.fetch = vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body }); };
const photo = () => new File([new Uint8Array([1, 2, 3])], "leaf.jpg", { type: "image/jpeg" });

async function check(user) {
  await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
  await user.upload(screen.getByTestId("gallery-input"), photo());
  await user.click(screen.getByRole("button", { name: /পাতাটি পরীক্ষা করুন/ }));
}

test("starts in Bangla and switches to English", async () => {
  const user = userEvent.setup(); mount();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("পাতার ছবি তুলুন");
  await user.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Snap a rice leaf");
});

test("confident result shows the disease, confidence, heatmap and no treatment advice", async () => {
  const user = userEvent.setup(); mockApi(OK); mount(); await check(user);
  expect(await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" })).toBeInTheDocument();
  expect(screen.getByText("৯৭%")).toBeInTheDocument();
  expect(screen.getByTestId("heatmap")).toBeInTheDocument();
  expect(screen.getByText(/ও মাত্রা এখানে কখনও দেওয়া হয় না/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /কৃষি কর্মকর্তার সময় নিন/ })).toBeEnabled();
  expect(global.fetch.mock.calls[0][0]).toContain("/api/predict");
});

test("not sure result does NOT name a disease as the answer", async () => {
  const user = userEvent.setup(); mockApi(NOT_SURE); mount(); await check(user);
  expect(await screen.findByRole("heading", { level: 1, name: "নিশ্চিত নই" })).toBeInTheDocument();
  expect(screen.queryByTestId("heatmap")).not.toBeInTheDocument();
  expect(screen.getByText(/সবচেয়ে কাছের অনুমান/)).toBeInTheDocument();
  expect(screen.getByText(/৭টির বাইরেও হতে পারে/)).toBeInTheDocument();
});

test("bad photo explains what to fix", async () => {
  const user = userEvent.setup(); mockApi(BAD); mount(); await check(user);
  expect(await screen.findByText(/ছবি ঝাপসা/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "আবার চেষ্টা করুন" })).toBeInTheDocument();
});

test("a photo that is not a rice leaf is refused instead of being given a disease name", async () => {
  const user = userEvent.setup(); mockApi(NOT_LEAF); mount(); await check(user);
  expect(await screen.findByRole("heading", { level: 1, name: "এটি ধানের পাতার ছবি মনে হচ্ছে না" })).toBeInTheDocument();
  expect(screen.queryByTestId("heatmap")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "আবার চেষ্টা করুন" })).toBeInTheDocument();
});

test("network failure shows a readable error and can retry", async () => {
  const user = userEvent.setup(); global.fetch = vi.fn().mockRejectedValue(new Error("down")); mount(); await check(user);
  expect(await screen.findByRole("alert")).toHaveTextContent("সার্ভারের সঙ্গে যোগ হয়নি");
  await user.click(screen.getByRole("button", { name: "আবার চেষ্টা করুন" }));
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("ছবিটি ঠিক আছে?");
});

test("history keeps results on the device (no photo) and can be cleared", async () => {
  const user = userEvent.setup(); mockApi(OK); mount(); await check(user);
  await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" });
  await user.click(screen.getAllByRole("button", { name: "আগের ফল" })[0]);
  expect(await screen.findByText("ব্লাস্ট")).toBeInTheDocument();
  expect(localStorage.getItem("dhancheck.history.v1")).not.toMatch(/blob|base64/);
  await user.click(screen.getByRole("button", { name: /সব মুছে ফেলুন/ }));
  expect(screen.getByText(/এখনো কোনো ছবি পরীক্ষা করা হয়নি/)).toBeInTheDocument();
});

test("capture screen says what the app knows and does not know, and offers sample photos", async () => {
  const user = userEvent.setup(); mount();
  await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
  expect(screen.getByText(/এখনো চেনে না: লিফ স্ক্যাল্ড/)).toBeInTheDocument();
  expect(screen.getByTestId("sample-Blast")).toBeInTheDocument();
  expect(screen.getByTestId("sample-Normal_Leaf")).toBeInTheDocument();
});

test("tapping a sample photo opens the preview with that photo", async () => {
  const user = userEvent.setup();
  global.fetch = vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob([new Uint8Array([1, 2, 3])], { type: "image/jpeg" }) });
  mount();
  await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
  await user.click(screen.getByTestId("sample-Tungro"));
  expect(await screen.findByRole("heading", { level: 1, name: "ছবিটি ঠিক আছে?" })).toBeInTheDocument();
  expect(global.fetch.mock.calls[0][0]).toBe("/samples/Tungro.jpg");
});

test("every result screen reminds the user the model knows only seven conditions", async () => {
  const user = userEvent.setup(); mockApi(OK); mount(); await check(user);
  expect(await screen.findByText(/শুধু ৭টি অবস্থা চেনে/)).toBeInTheDocument();
});
