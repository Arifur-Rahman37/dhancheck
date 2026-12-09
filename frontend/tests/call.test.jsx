import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import Call, { clock } from "../src/screens/Call";
import { CallSession, micErrorKind } from "../src/callSession";
import { DICT, LangProvider } from "../src/i18n";

const T = DICT.bn;
const fill = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => o[k]);

// ---------- fakes ----------
const track = () => ({ enabled: true, stop: vi.fn() });
const fakeStream = (tr = track()) => ({ getTracks: () => [tr], getAudioTracks: () => [tr], tr });

class FakePC {
  constructor(cfg) {
    Object.assign(this, { cfg, connectionState: "new", signalingState: "stable", localDescription: null, remoteDescription: null, tracks: [], added: [], closed: false });
    FakePC.all.push(this);
  }
  addTrack(t) { this.tracks.push(t); }
  async createOffer() { return { type: "offer", sdp: "offer-sdp" }; }
  async createAnswer() { return { type: "answer", sdp: "answer-sdp" }; }
  async setLocalDescription(d) { this.localDescription = d; this.signalingState = d.type === "offer" ? "have-local-offer" : "stable"; }
  async setRemoteDescription(d) { this.remoteDescription = d; this.signalingState = d.type === "offer" ? "have-remote-offer" : "stable"; }
  async addIceCandidate(c) { this.added.push({ c, afterRemote: !!this.remoteDescription }); }
  close() { this.closed = true; this.connectionState = "closed"; }
  setState(s) { this.connectionState = s; this.onconnectionstatechange?.(); }
  async getStats() {
    return new Map([["in", { id: "in", type: "inbound-rtp", kind: "audio", bytesReceived: 4200, packetsReceived: 21 }], ["out", { id: "out", type: "outbound-rtp", kind: "audio", bytesSent: 3900 }],
      ["pair", { id: "pair", type: "candidate-pair", selected: true, localCandidateId: "l", remoteCandidateId: "r" }], ["l", { id: "l", candidateType: "host" }], ["r", { id: "r", candidateType: "srflx" }]]);
  }
}
FakePC.all = [];

/** An in-memory mailbox with the same rules as the server's: each side reads only what the other side sent. */
function mailbox() {
  const items = [];
  let n = 0;
  const api = (role) => ({
    send: vi.fn(async (bid, type, data) => { items.push({ id: ++n, from: role, type, data: data ?? {} }); return { id: n }; }),
    poll: vi.fn(async (bid, after) => {
      const mine = items.filter((i) => i.id > after && i.from !== role);
      return { items: mine.map(({ id, type, data }) => ({ id, type, data })), last_id: Math.max(after, ...mine.map((i) => i.id)), other_present: true };
    }),
  });
  return { items, api, put: (from, type, data) => items.push({ id: ++n, from, type, data: data ?? {} }) };
}

function party(role, mb, extra = {}) {
  const pcs = [];
  const stream = fakeStream();
  const RTC = class extends FakePC { constructor(c) { super(c); pcs.push(this); } };
  const api = mb.api(role);
  const changes = [];
  const s = new CallSession({ bid: 5, role, ice: { ice_servers: [{ urls: ["stun:x"] }], relay_only: false }, api, RTC, getUserMedia: vi.fn(async () => stream),
    onChange: (v) => changes.push(v.phase), pollMs: 5, ...extra });
  return { s, pcs, stream, api, changes };
}
const kinds = (mb, from) => mb.items.filter((i) => i.from === from).map((i) => i.type);

describe("call session (two phones through the mailbox)", () => {
  test("the officer offers, the farmer answers, candidates cross, both reach connected and the audio counters move", async () => {
    const mb = mailbox();
    const f = party("farmer", mb), o = party("officer", mb);
    await f.s.join();
    await o.s.join();
    await waitFor(() => expect(kinds(mb, "farmer")).toContain("answer"));
    expect(kinds(mb, "officer")).toEqual(["hello", "offer"]);
    expect(mb.items.find((i) => i.type === "offer").data).toEqual({ type: "offer", sdp: "offer-sdp" });
    expect(f.pcs).toHaveLength(1);
    expect(f.pcs[0].remoteDescription).toEqual({ type: "offer", sdp: "offer-sdp" });
    await waitFor(() => expect(o.pcs[0].remoteDescription).toEqual({ type: "answer", sdp: "answer-sdp" }));
    // ICE candidates trickle both ways
    await act(async () => { o.pcs[0].onicecandidate({ candidate: { toJSON: () => ({ candidate: "o1", sdpMid: "0" }) } }); f.pcs[0].onicecandidate({ candidate: { toJSON: () => ({ candidate: "f1", sdpMid: "0" }) } }); });
    await waitFor(() => expect(f.pcs[0].added.map((a) => a.c.candidate)).toEqual(["o1"]));
    await waitFor(() => expect(o.pcs[0].added.map((a) => a.c.candidate)).toEqual(["f1"]));
    await act(async () => { o.pcs[0].setState("connected"); f.pcs[0].setState("connected"); });
    expect(o.s.phase).toBe("connected");
    expect(f.s.phase).toBe("connected");
    expect(o.s.view.connectedAt).toBeGreaterThan(0);
    expect(await o.s.stats()).toEqual({ connectionState: "connected", bytesReceived: 4200, bytesSent: 3900, packetsReceived: 21, localType: "host", remoteType: "srflx" });
    await o.s.hangUp(); await f.s.hangUp();
  });

  test("a candidate that arrives before the offer waits and is added only after the remote description", async () => {
    const mb = mailbox();
    const f = party("farmer", mb);
    mb.put("officer", "candidate", { candidate: "early" });
    mb.put("officer", "offer", { type: "offer", sdp: "offer-sdp" });
    mb.put("officer", "candidate", { candidate: "late" });
    await f.s.join();
    await waitFor(() => expect(f.pcs[0]?.added.length).toBeGreaterThan(0));
    // the "early" one belongs to a connection that no longer exists: the offer starts a fresh one, so only the later one is added
    expect(f.pcs[0].added.every((a) => a.afterRemote)).toBe(true);
    expect(f.pcs[0].added.map((a) => a.c.candidate)).toContain("late");
    await f.s.hangUp();
  });

  test("a candidate that arrives while a connection waits for its answer is queued, then added", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.pcs[0]?.signalingState).toBe("have-local-offer"));
    mb.put("farmer", "candidate", { candidate: "c-before-answer" });
    await new Promise((r) => setTimeout(r, 40));
    expect(o.pcs[0].added).toEqual([]);                                   // no remote description yet
    mb.put("farmer", "answer", { type: "answer", sdp: "answer-sdp" });
    await waitFor(() => expect(o.pcs[0].added).toEqual([{ c: { candidate: "c-before-answer" }, afterRemote: true }]));
    await o.s.hangUp();
  });

  test("hanging up sends bye, closes the connection, releases the microphone and stops polling", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    await o.s.join();
    mb.put("farmer", "hello");
    await waitFor(() => expect(o.pcs).toHaveLength(1));
    await o.s.hangUp();
    expect(kinds(mb, "officer").at(-1)).toBe("bye");
    expect(o.pcs[0].closed).toBe(true);
    expect(o.stream.tr.stop).toHaveBeenCalled();
    expect(o.s.phase).toBe("ended");
    const polls = o.api.poll.mock.calls.length;
    await new Promise((r) => setTimeout(r, 40));
    expect(o.api.poll.mock.calls.length).toBe(polls);
    await o.s.hangUp();                                                   // a second hang-up does nothing
    expect(kinds(mb, "officer").filter((k) => k === "bye")).toHaveLength(1);
  });

  test("when the other side says bye the connection closes but we keep waiting; a new hello starts a fresh offer", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.pcs).toHaveLength(1));
    await act(async () => o.pcs[0].setState("connected"));
    mb.put("farmer", "bye");
    await waitFor(() => expect(o.s.phase).toBe("remote_left"));
    expect(o.pcs[0].closed).toBe(true);
    expect(o.stream.tr.stop).not.toHaveBeenCalled();                      // still on the call screen, mic kept
    mb.put("farmer", "hello");
    await waitFor(() => expect(o.pcs).toHaveLength(2));
    expect(o.s.phase).toBe("connecting");
    expect(kinds(mb, "officer").filter((k) => k === "offer")).toHaveLength(2);
    await o.s.hangUp();
  });

  test("a farmer who sees a new hello from the officer drops the old connection and waits for a new offer", async () => {
    const mb = mailbox();
    const f = party("farmer", mb);
    mb.put("officer", "hello");
    mb.put("officer", "offer", { type: "offer", sdp: "offer-sdp" });
    await f.s.join();
    await waitFor(() => expect(f.pcs).toHaveLength(1));
    mb.put("officer", "hello");
    await waitFor(() => expect(f.pcs[0].closed).toBe(true));
    expect(f.s.phase).toBe("waiting");
    mb.put("officer", "offer", { type: "offer", sdp: "offer-2" });
    await waitFor(() => expect(f.pcs).toHaveLength(2));
    expect(f.pcs[1].remoteDescription.sdp).toBe("offer-2");
    await f.s.hangUp();
  });

  test("a failed connection ends in 'failed' with the microphone released", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.pcs).toHaveLength(1));
    await act(async () => o.pcs[0].setState("failed"));
    expect(o.s.phase).toBe("failed");
    expect(o.stream.tr.stop).toHaveBeenCalled();
    expect(o.pcs[0].closed).toBe(true);
  });

  test("never connecting within the time limit is a failure, and a weak link that does not recover too", async () => {
    const mb = mailbox();
    const o = party("officer", mb, { giveUpMs: 30, unstableMs: 30 });
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.s.phase).toBe("failed"));
    const mb2 = mailbox();
    const o2 = party("officer", mb2, { giveUpMs: 1000, unstableMs: 30 });
    mb2.put("farmer", "hello");
    await o2.s.join();
    await waitFor(() => expect(o2.pcs).toHaveLength(1));
    await act(async () => o2.pcs[0].setState("connected"));
    await act(async () => o2.pcs[0].setState("disconnected"));
    expect(o2.s.phase).toBe("unstable");
    await waitFor(() => expect(o2.s.phase).toBe("failed"));
  });

  test("a weak link that comes back goes to connected again", async () => {
    const mb = mailbox();
    const o = party("officer", mb, { unstableMs: 200 });
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.pcs).toHaveLength(1));
    await act(async () => o.pcs[0].setState("connected"));
    const since = o.s.view.connectedAt;
    await act(async () => o.pcs[0].setState("disconnected"));
    await act(async () => o.pcs[0].setState("connected"));
    expect(o.s.phase).toBe("connected");
    expect(o.s.view.connectedAt).toBe(since);
    await o.s.hangUp();
  });

  test("when the mailbox closes before the call connects it is 'closed'; once connected the voice carries on", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    o.api.poll.mockRejectedValue({ status: 403, kind: "call_closed" });
    await o.s.join();
    await waitFor(() => expect(o.s.phase).toBe("closed"));
    expect(o.stream.tr.stop).toHaveBeenCalled();

    const mb2 = mailbox();
    const o2 = party("officer", mb2);
    mb2.put("farmer", "hello");
    await o2.s.join();
    await waitFor(() => expect(o2.pcs).toHaveLength(1));
    await act(async () => o2.pcs[0].setState("connected"));
    o2.api.poll.mockRejectedValue({ status: 403, kind: "call_closed" });
    await new Promise((r) => setTimeout(r, 40));
    expect(o2.s.phase).toBe("connected");
    expect(o2.pcs[0].closed).toBe(false);
    await o2.s.hangUp();
  });

  test("many failed polls in a row end in 'lost'", async () => {
    const mb = mailbox();
    const o = party("officer", mb, { maxPollFailures: 3 });
    o.api.poll.mockRejectedValue({ kind: "network" });
    await o.s.join();
    await waitFor(() => expect(o.s.phase).toBe("lost"));
  });

  test("a refused microphone stops the call before it starts and sends nothing", async () => {
    const mb = mailbox();
    const o = party("officer", mb, { getUserMedia: vi.fn(async () => { throw Object.assign(new Error("x"), { name: "NotAllowedError" }); }) });
    await o.s.join();
    expect(o.s.view).toMatchObject({ phase: "idle", error: "denied" });
    expect(mb.items).toEqual([]);
    expect(micErrorKind({ name: "NotFoundError" })).toBe("none");
    expect(micErrorKind({ name: "AbortError" })).toBe("other");
  });

  test("hanging up while the phone is still asking for the microphone releases it as soon as it is given", async () => {
    const mb = mailbox();
    let give;
    const stream = fakeStream();
    const o = party("officer", mb, { getUserMedia: () => new Promise((r) => { give = () => r(stream); }) });
    const joined = o.s.join();
    await o.s.hangUp();
    give();
    await joined;
    expect(stream.tr.stop).toHaveBeenCalled();
    expect(mb.items).toEqual([]);
  });

  test("relay-only asks the browser to use only the relay; the servers come from the API answer", async () => {
    const mb = mailbox();
    const o = party("officer", mb, { ice: { ice_servers: [{ urls: ["turn:r:3478"], username: "u", credential: "c" }], relay_only: true } });
    mb.put("farmer", "hello");
    await o.s.join();
    await waitFor(() => expect(o.pcs).toHaveLength(1));
    expect(o.pcs[0].cfg).toEqual({ iceServers: [{ urls: ["turn:r:3478"], username: "u", credential: "c" }], iceTransportPolicy: "relay" });
    await o.s.hangUp();
  });

  test("muting switches the microphone track off and on", async () => {
    const mb = mailbox();
    const o = party("officer", mb);
    await o.s.join();
    o.s.setMuted(true);
    expect(o.stream.tr.enabled).toBe(false);
    expect(o.s.view.muted).toBe(true);
    o.s.setMuted(false);
    expect(o.stream.tr.enabled).toBe(true);
    await o.s.hangUp();
  });
});

// ---------- the screen ----------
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
    if (hit === undefined) hit = [404, { detail: "not_found" }];
    if (typeof hit === "function") hit = hit(typeof raw === "string" ? JSON.parse(raw) : raw);
    const [status, data] = hit;
    return { ok: status < 400, status, json: async () => data };
  });
}
const sent = (type) => calls.filter((c) => c.method === "POST" && c.path === "/bookings/5/call/signal" && c.body.type === type);

const STATE = { allowed: true, reason: "ok", opens_at: "2026-12-10T03:50:00Z", closes_at: "2026-12-10T05:00:00Z", window_relaxed: false, role: "farmer", other_present: false,
  farmer_label: "Farmer #5", officer_label: "Dr Anwar", slot: { id: 9, starts_at: "2026-12-10T04:00:00Z", duration_min: 30 } };
const ICE = { ice_servers: [], relay_only: false, mode: "none", ttl_seconds: 3600, note: "" };
let stream;
const mount = (props = {}) => render(<LangProvider><Call id="5" pollMs={10} {...props} /></LangProvider>);

beforeEach(() => {
  FakePC.all = [];
  stream = fakeStream();
  global.RTCPeerConnection = FakePC;
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: vi.fn(async () => stream) } });
  window.location.hash = "";
});
afterEach(() => { delete global.RTCPeerConnection; });

describe("call screen", () => {
  test("a booking whose call is not open says why and offers no Join button", async () => {
    fake({ "GET /bookings/5/call": [200, { ...STATE, allowed: false, reason: "too_early" }], "GET /calls/ice": [200, ICE] });
    mount();
    expect(await screen.findByText(/কল এখনো খোলেনি/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: T.clJoin })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: T.clBackFarmer })).toHaveAttribute("href", "#/bookings");
    expect(screen.getByText(T.clWindow)).toBeInTheDocument();
  });

  test("an unpaid booking and a finished window have their own plain sentences", async () => {
    fake({ "GET /bookings/5/call": [200, { ...STATE, allowed: false, reason: "closed_not_confirmed" }], "GET /calls/ice": [200, ICE] });
    mount();
    expect(await screen.findByText(T.clClosed_closed_not_confirmed)).toBeInTheDocument();
  });

  test("a booking that is not yours shows the not-found message", async () => {
    fake({ "GET /bookings/5/call": [404, { detail: "booking_not_found" }], "GET /calls/ice": [200, ICE] });
    mount();
    expect(await screen.findByRole("alert")).toHaveTextContent(T.e_booking_not_found);
  });

  test("the demo note shows when the time window is off, and who is waiting", async () => {
    fake({ "GET /bookings/5/call": [200, { ...STATE, window_relaxed: true, other_present: true }], "GET /calls/ice": [200, ICE] });
    mount();
    expect(await screen.findByText(T.clRelaxed)).toBeInTheDocument();
    expect(screen.getByText(fill(T.clOtherHere, { name: "Dr Anwar" }))).toBeInTheDocument();
    expect(screen.getByText(T.clPrivacy)).toBeInTheDocument();
  });

  test("joining asks for the microphone, sends hello, and waits", async () => {
    fake({ "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 1 }], "GET /bookings/5/call/signal": [200, { items: [], last_id: 0, other_present: false }] });
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    await waitFor(() => expect(sent("hello")).toHaveLength(1));
    expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledWith(expect.objectContaining({ video: false }));
    expect((await screen.findAllByText(fill(T.clWaiting, { name: "Dr Anwar" }))).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: T.clHangUp })).toBeInTheDocument();
  });

  test("a refused microphone shows the instruction and the Join button stays", async () => {
    fake({ "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 1 }] });
    navigator.mediaDevices.getUserMedia.mockRejectedValue(Object.assign(new Error("no"), { name: "NotAllowedError" }));
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    expect(await screen.findByRole("alert")).toHaveTextContent(T.clMic_denied);
    expect(screen.getByRole("button", { name: T.clJoin })).toBeInTheDocument();
    expect(sent("hello")).toHaveLength(0);
  });

  test("the officer, seeing the farmer's hello, sends an offer; the farmer, seeing an offer, sends an answer", async () => {
    let n = 0;
    fake({
      "GET /bookings/5/call": [200, { ...STATE, role: "officer", other_present: true }], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 1 }],
      "GET /bookings/5/call/signal": () => [200, n++ === 0 ? { items: [{ id: 1, type: "hello", data: {} }], last_id: 1, other_present: true } : { items: [], last_id: 1, other_present: true }],
    });
    const user = userEvent.setup();
    const { unmount } = mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    await waitFor(() => expect(sent("offer")).toHaveLength(1));
    expect(sent("offer")[0].body.data).toEqual({ type: "offer", sdp: "offer-sdp" });
    unmount();

    let m = 0;
    fake({
      "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 2 }],
      "GET /bookings/5/call/signal": () => [200, m++ === 0 ? { items: [{ id: 1, type: "offer", data: { type: "offer", sdp: "offer-sdp" } }], last_id: 1, other_present: true } : { items: [], last_id: 1, other_present: true }],
    });
    mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    await waitFor(() => expect(sent("answer")).toHaveLength(1));
    expect(sent("answer")[0].body.data).toEqual({ type: "answer", sdp: "answer-sdp" });
  });

  test("connected: a running clock, a mute switch that really mutes, and a hang-up that ends the call and frees the microphone", async () => {
    let polled = 0;
    fake({
      "GET /bookings/5/call": [200, { ...STATE, role: "officer" }], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 1 }],
      "GET /bookings/5/call/signal": () => [200, polled++ === 0 ? { items: [{ id: 1, type: "hello", data: {} }], last_id: 1, other_present: true } : { items: [], last_id: 1, other_present: true }],
    });
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    await waitFor(() => expect(FakePC.all).toHaveLength(1));
    await act(async () => FakePC.all[0].setState("connected"));
    expect((await screen.findAllByText(T.clConnected)).length).toBeGreaterThan(0);
    expect(screen.getByLabelText(`${T.clDuration}: ${clock(0, "bn")}`)).toBeInTheDocument();
    const mute = screen.getByRole("button", { name: T.clMute });
    expect(mute).toHaveAttribute("aria-pressed", "false");
    await user.click(mute);
    expect(stream.tr.enabled).toBe(false);
    expect(screen.getByRole("button", { name: T.clUnmute })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(T.clMuted)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: T.clHangUp }));
    await waitFor(() => expect(sent("bye")).toHaveLength(1));
    expect(stream.tr.stop).toHaveBeenCalled();
    expect(FakePC.all[0].closed).toBe(true);
    expect((await screen.findAllByText(/কল শেষ হয়েছে/)).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: T.clJoinAgain })).toBeInTheDocument();
  });

  test("leaving the screen while on a call sends bye and releases the microphone", async () => {
    fake({ "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, ICE], "POST /bookings/5/call/signal": [201, { id: 1 }], "GET /bookings/5/call/signal": [200, { items: [], last_id: 0, other_present: false }] });
    const user = userEvent.setup();
    const { unmount } = mount();
    await user.click(await screen.findByRole("button", { name: T.clJoin }));
    await waitFor(() => expect(sent("hello")).toHaveLength(1));
    unmount();
    await waitFor(() => expect(sent("bye")).toHaveLength(1));
    expect(stream.tr.stop).toHaveBeenCalled();
  });

  test("the debug window shows only counters", async () => {
    fake({ "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, ICE] });
    mount();
    await screen.findByRole("button", { name: T.clJoin });
    expect(Object.keys(window.__dhancheckCall).sort()).toEqual(["phase", "stats"]);
    expect(window.__dhancheckCall.phase()).toBe("idle");
    expect(await window.__dhancheckCall.stats()).toBeNull();
  });

  test("the privacy text names the relay when relay-only is on", async () => {
    fake({ "GET /bookings/5/call": [200, STATE], "GET /calls/ice": [200, { ...ICE, relay_only: true, mode: "relay_only" }] });
    mount();
    expect(await screen.findByText(T.clPrivacyRelay)).toBeInTheDocument();
  });

  test("the clock is mm:ss with Bangla digits in Bangla", () => {
    expect(clock(187000, "bn")).toBe("০৩:০৭");
    expect(clock(187000, "en")).toBe("03:07");
    expect(clock(-5, "en")).toBe("00:00");
  });
});
