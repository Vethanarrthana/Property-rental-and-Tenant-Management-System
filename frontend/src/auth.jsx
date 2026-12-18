import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, post, setSessionEndHandler, tokens } from "./api";

const AuthCtx = createContext(null);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!!tokens.get());

  useEffect(() => {
    setSessionEndHandler(() => setUser(null));
    if (!tokens.get()) return;
    api("/api/auth/me")
      .then((d) => setUser(d.user))
      .catch(() => tokens.clear())
      .finally(() => setLoading(false));
  }, []);

  const acceptSession = useCallback((d) => {
    tokens.set({ access_token: d.access_token, refresh_token: d.refresh_token });
    setUser(d.user);
  }, []);

  const login = async (email, password) => { const d = await post("/api/auth/login", { email, password }); acceptSession(d); return d.user; };
  const register = async (form) => acceptSession(await post("/api/auth/register", form));
  const logout = async () => {
    try { await post("/api/auth/logout"); } catch { /* token may already be gone */ }
    tokens.clear();
    setUser(null);
  };

  return (
    <AuthCtx.Provider value={{ user, setUser, loading, login, register, logout, acceptSession }}>{children}</AuthCtx.Provider>
  );
}
