// One live voice call, with no React in it so it can be tested on its own (docs/LIVE_CALL_BN.md).
//
// The audio goes straight between the two phones (WebRTC). The server is only a mailbox for the setup messages
// (hello, offer, answer, candidate, bye) that we poll about once a second.
// The OFFICER always makes the offer. A "hello" from the other side means "I just (re)joined": the officer starts a fresh offer,
// the farmer drops the old connection and waits for it. Everything is released on hangUp(): the microphone, the connection, the timers.

const PHASES_LIVE = new Set(["waiting", "connecting", "connected", "unstable", "remote_left"]);

export function micErrorKind(e) {
  const n = e?.name;
  if (n === "NotAllowedError" || n === "SecurityError" || n === "PermissionDeniedError") return "denied";
  if (n === "NotFoundError" || n === "OverconstrainedError" || n === "DevicesNotFoundError") return "none";
  return "other";
}

export class CallSession {
  constructor({ bid, role, ice, api, onChange, pollMs = 1000, hiddenPollMs = 4000, giveUpMs = 30000, unstableMs = 10000, maxPollFailures = 8,
    RTC = globalThis.RTCPeerConnection, getUserMedia = (c) => navigator.mediaDevices.getUserMedia(c) }) {
    Object.assign(this, { bid, role, ice: ice || { ice_servers: [], relay_only: false }, api, onChange, pollMs, hiddenPollMs, giveUpMs, unstableMs, maxPollFailures, RTC, getUserMedia });
    this.view = { phase: "idle", muted: false, remoteHere: false, error: null, remoteStream: null, connectedAt: null, endedAfterMs: null };
    this.alive = false;
    this.closed = false;
    this.cursor = 0;
    this.failures = 0;
    this.pc = null;
    this.local = null;
    this.pending = [];
    this.said = false;                // true once we have told the other side we are here (so a "bye" means something)
    this.sendChain = Promise.resolve();
    this.timers = {};
    this.polling = null;
  }

  set(patch) {
    this.view = { ...this.view, ...patch };
    this.onChange?.(this.view);
  }

  get phase() { return this.view.phase; }

  // ---------- start / stop ----------

  async join() {
    if (this.alive) return;
    this.alive = true;
    this.closed = false;
    this.cursor = 0;
    this.failures = 0;
    this.pending = [];
    this.said = false;
    this.set({ phase: "mic", error: null, muted: false, remoteStream: null, connectedAt: null, endedAfterMs: null });
    let stream;
    try {
      stream = await this.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }, video: false });
    } catch (e) {
      this.alive = false;
      this.set({ phase: "idle", error: micErrorKind(e) });
      return;
    }
    if (!this.alive) { stream.getTracks().forEach((t) => t.stop()); return; }      // hung up while the phone was asking
    this.local = stream;
    this.set({ phase: "waiting" });
    this.said = true;
    try {
      await this.api.send(this.bid, "hello");
    } catch (e) {
      this.signalFailed(e);
      return;
    }
    if (this.alive) this.schedule(0);
  }

  /** Leave the call. `notify` tells the other side with a "bye"; leaving a screen or closing a tab may not manage to. */
  async hangUp(notify = true) {
    const wasAlive = this.alive;
    const since = this.view.connectedAt;
    this.alive = false;
    this.closed = true;
    this.clearTimers();
    this.polling?.abort?.();
    this.closePc();
    this.stopLocal();
    if (wasAlive) this.set({ phase: "ended", remoteStream: null, endedAfterMs: since ? Date.now() - since : null });
    if (notify && wasAlive && this.said) { try { await this.api.send(this.bid, "bye"); } catch { /* the other side will notice on its own */ } }
  }

  setMuted(muted) {
    this.local?.getAudioTracks?.().forEach((t) => { t.enabled = !muted; });
    this.set({ muted });
  }

  // ---------- polling ----------

  interval() {
    const hidden = typeof document !== "undefined" && document.hidden;
    return hidden && this.phase === "connected" ? this.hiddenPollMs : this.pollMs;
  }

  schedule(ms) {
    clearTimeout(this.timers.poll);
    if (!this.alive) return;
    this.timers.poll = setTimeout(() => this.tick(), ms);
  }

  async tick() {
    if (!this.alive) return;
    let res;
    this.polling = typeof AbortController === "function" ? new AbortController() : null;
    try {
      res = await this.api.poll(this.bid, this.cursor, this.polling?.signal);
      this.failures = 0;
    } catch (e) {
      if (!this.alive) return;
      if (e?.status === 403 || e?.status === 404 || e?.kind === "call_closed") { this.signallingClosed(); return; }
      this.failures += 1;
      if (this.failures >= this.maxPollFailures && this.phase !== "connected") { this.fail("lost"); return; }
      this.schedule(this.interval());
      return;
    }
    if (!this.alive) return;
    this.cursor = Math.max(this.cursor, res.last_id ?? 0);
    if (res.other_present !== this.view.remoteHere) this.set({ remoteHere: !!res.other_present });
    for (const item of res.items || []) {
      try { await this.handle(item); } catch { /* one bad message must not stop the call */ }
      if (!this.alive) return;
    }
    this.schedule(this.interval());
  }

  async handle(item) {
    const d = item.data || {};
    if (item.type === "hello") return this.onRemoteHello();
    if (item.type === "offer" && this.role === "farmer") return this.onOffer(d);
    if (item.type === "answer" && this.role === "officer") return this.onAnswer(d);
    if (item.type === "candidate") return this.onCandidate(d);
    if (item.type === "bye") return this.onRemoteBye();
    return undefined;
  }

  // ---------- negotiation ----------

  makePc() {
    const pc = new this.RTC({ iceServers: this.ice.ice_servers || [], iceTransportPolicy: this.ice.relay_only ? "relay" : "all" });
    this.local?.getTracks().forEach((t) => pc.addTrack(t, this.local));
    pc.onicecandidate = (e) => { if (pc === this.pc && e.candidate) this.queueSend("candidate", e.candidate.toJSON ? e.candidate.toJSON() : e.candidate, false); };
    pc.ontrack = (e) => {
      if (pc !== this.pc) return;
      const stream = (e.streams && e.streams[0]) || new MediaStream([e.track]);
      this.set({ remoteStream: stream });
    };
    pc.onconnectionstatechange = () => this.onConnection(pc);
    this.pc = pc;
    return pc;
  }

  closePc() {
    const pc = this.pc;
    this.pc = null;
    this.pending = [];
    clearTimeout(this.timers.giveUp);
    clearTimeout(this.timers.unstable);
    if (pc) { pc.onicecandidate = pc.ontrack = pc.onconnectionstatechange = null; try { pc.close(); } catch { /* already closed */ } }
    if (this.view.remoteStream) this.set({ remoteStream: null });
  }

  stopLocal() {
    this.local?.getTracks().forEach((t) => t.stop());
    this.local = null;
  }

  armGiveUp() {
    clearTimeout(this.timers.giveUp);
    this.timers.giveUp = setTimeout(() => { if (this.alive && this.phase === "connecting") this.fail("failed"); }, this.giveUpMs);
  }

  async onRemoteHello() {
    this.closePc();
    this.set({ remoteHere: true, connectedAt: null });
    if (this.role === "farmer") { this.set({ phase: "waiting" }); return; }      // the officer is about to send a fresh offer
    const pc = this.makePc();
    this.set({ phase: "connecting" });
    this.armGiveUp();
    await pc.setLocalDescription(await pc.createOffer());
    if (pc !== this.pc) return;
    const { type, sdp } = pc.localDescription;
    this.queueSend("offer", { type, sdp }, true);
  }

  async onOffer(d) {
    this.closePc();
    const pc = this.makePc();
    this.set({ phase: "connecting", connectedAt: null });
    this.armGiveUp();
    await pc.setRemoteDescription({ type: "offer", sdp: d.sdp });
    if (pc !== this.pc) return;
    await this.flush(pc);
    await pc.setLocalDescription(await pc.createAnswer());
    if (pc !== this.pc) return;
    const { type, sdp } = pc.localDescription;
    this.queueSend("answer", { type, sdp }, true);
  }

  async onAnswer(d) {
    const pc = this.pc;
    if (!pc || pc.signalingState !== "have-local-offer") return;
    await pc.setRemoteDescription({ type: "answer", sdp: d.sdp });
    if (pc === this.pc) await this.flush(pc);
  }

  async onCandidate(d) {
    const pc = this.pc;
    if (pc && pc.remoteDescription) { try { await pc.addIceCandidate(d); } catch { /* a stale candidate */ } } else this.pending.push(d);
  }

  async flush(pc) {
    const list = this.pending;
    this.pending = [];
    for (const c of list) { try { await pc.addIceCandidate(c); } catch { /* a stale candidate */ } }
  }

  onRemoteBye() {
    this.closePc();
    this.set({ phase: "remote_left", remoteHere: false, connectedAt: null });
  }

  onConnection(pc) {
    if (pc !== this.pc || !this.alive) return;
    const s = pc.connectionState;
    if (s === "connected") {
      clearTimeout(this.timers.giveUp);
      clearTimeout(this.timers.unstable);
      this.set({ phase: "connected", connectedAt: this.view.connectedAt || Date.now() });
    } else if (s === "disconnected") {
      if (this.phase === "connected") this.set({ phase: "unstable" });
      clearTimeout(this.timers.unstable);
      this.timers.unstable = setTimeout(() => { if (this.alive && this.pc === pc && this.phase === "unstable") this.fail("failed"); }, this.unstableMs);
    } else if (s === "failed") {
      this.fail("failed");
    }
  }

  // ---------- sending ----------

  queueSend(type, data, critical) {
    if (this.closed) return;
    this.sendChain = this.sendChain.then(() => (this.closed ? undefined : this.api.send(this.bid, type, data)))
      .catch((e) => { if (critical || e?.status === 403) this.signalFailed(e); });
  }

  signalFailed(e) {
    if (!this.alive) return;
    if (e?.status === 403 || e?.kind === "call_closed") this.signallingClosed(); else this.fail("lost");
  }

  signallingClosed() {
    if (this.phase === "connected") { this.polling?.abort?.(); clearTimeout(this.timers.poll); return; }   // the voice carries on without the mailbox
    this.fail("closed");
  }

  fail(kind) {
    this.alive = false;
    this.closed = true;
    this.clearTimers();
    this.polling?.abort?.();
    this.closePc();
    this.stopLocal();
    this.set({ phase: kind, remoteStream: null, connectedAt: null });
    if (this.said) this.api.send(this.bid, "bye").catch(() => {});
  }

  clearTimers() {
    Object.values(this.timers).forEach(clearTimeout);
    this.timers = {};
  }

  // ---------- numbers for the screen and the tests ----------

  /** Bytes and packets of the audio, and what kind of path was chosen (host/srflx = direct, relay = through the relay). */
  async stats() {
    const pc = this.pc;
    if (!pc) return null;
    const rep = await pc.getStats();
    const out = { connectionState: pc.connectionState, bytesReceived: 0, bytesSent: 0, packetsReceived: 0, localType: null, remoteType: null };
    const byId = {};
    rep.forEach((r) => { byId[r.id] = r; });
    rep.forEach((r) => {
      if (r.type === "inbound-rtp" && (r.kind || r.mediaType) === "audio") { out.bytesReceived += r.bytesReceived || 0; out.packetsReceived += r.packetsReceived || 0; }
      if (r.type === "outbound-rtp" && (r.kind || r.mediaType) === "audio") out.bytesSent += r.bytesSent || 0;
      if (r.type === "candidate-pair" && (r.selected || (r.nominated && r.state === "succeeded"))) {
        out.localType = byId[r.localCandidateId]?.candidateType ?? out.localType;
        out.remoteType = byId[r.remoteCandidateId]?.candidateType ?? out.remoteType;
      }
    });
    return out;
  }
}

export const isLive = (phase) => PHASES_LIVE.has(phase);
