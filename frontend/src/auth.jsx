import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "./api";

const ANON = { user: null, ready: true, role: null, token: null, login: async () => { throw new Error("no provider"); }, register: async () => { throw new Error("no provider"); }, logout: () => {}, refresh: async () => null, setUser: () => {} };
const Ctx = createContext(ANON);

/** Signed-in user, token and role. The token lives in localStorage (see api.js); the user comes from GET /me. */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(() => !getToken());

  useEffect(() => {
    let live = true;
    if (getToken()) {
      api.me().then((u) => { if (live && u && u.role) setUser(u); }).catch(() => { /* 401 clears the token in api.js */ }).finally(() => { if (live) setReady(true); });
    }
    const out = () => setUser(null);
    window.addEventListener("dhan:signout", out);
    return () => { live = false; window.removeEventListener("dhan:signout", out); };
  }, []);

  const accept = useCallback((r) => { setToken(r.token); setUser(r.user); return r.user; }, []);
  const value = useMemo(() => ({
    user, ready, role: user?.role ?? null, token: user ? getToken() : null,
    login: async (email, password) => accept(await api.login(email, password)),
    register: async (body) => accept(await api.register(body)),
    logout: () => { setToken(null); setUser(null); },
    refresh: async () => { const u = await api.me(); setUser(u); return u; },
    setUser,
  }), [user, ready, accept]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export const useAuth = () => useContext(Ctx);
