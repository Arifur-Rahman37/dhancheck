import { request } from "./api";

/** The few calls the voice-call screen needs (docs/API_CONTRACT.md section 9). The server only carries setup messages, never audio. */
export const callApi = {
  ice: () => request("/calls/ice"),
  state: (bid) => request(`/bookings/${bid}/call`),
  send: (bid, type, data) => request(`/bookings/${bid}/call/signal`, { method: "POST", body: data === undefined ? { type } : { type, data } }),
  poll: (bid, after, signal) => request(`/bookings/${bid}/call/signal?after=${after}`, { signal }),
};
