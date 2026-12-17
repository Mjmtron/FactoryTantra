import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, refreshSession, setAccessToken, setSessionLostHandler } from "./api";

export type User = {
  id: number; username: string; full_name: string; role: string; permissions: string[];
  xp_enabled?: boolean; xp?: number; level?: number; department?: string | null; job_title?: string | null;
};
type Ctx = {
  user: User | null; loading: boolean; mustChangePassword: boolean;
  login: (u: string, p: string) => Promise<void>; logout: () => Promise<void>;
  has: (...perms: string[]) => boolean; hasAny: (...perms: string[]) => boolean; mode: Mode; clearMustChange: () => void;
};
export type Mode = "management" | "employee" | "developer" | "none";

/** What kind of workspace a user gets, derived from permissions only (roles are configurable data, so no role names here). */
export function modeOf(perms: string[]): Mode {
  const p = new Set(perms);
  if (["dashboard.owner", "orders.write", "employees.write", "tasks.assign"].some((x) => p.has(x))) return "management";
  if ([...p].some((x) => x.startsWith("dev."))) return "developer";
  if (p.has("production.update_own") || p.has("orders.read")) return "employee";
  return "none";
}

const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [mustChangePassword, setMust] = useState(false);

  const loadMe = useCallback(async () => { setUser(await api<User>("/auth/me")); }, []);

  useEffect(() => {
    setSessionLostHandler(() => { setAccessToken(null); setUser(null); });
    (async () => {
      try { if (await refreshSession()) await loadMe(); } catch { /* not signed in */ }
      setLoading(false);
    })();
    return () => setSessionLostHandler(null);
  }, [loadMe]);

  const login = useCallback(async (username: string, password: string) => {
    const j = await api("/auth/web/login", { method: "POST", body: { username, password, device_name: navigator.userAgent.includes("Edg") ? "Edge" : "Chrome" } });
    setAccessToken(j.access_token);
    setMust(!!j.must_change_password);
    await loadMe();
  }, [loadMe]);

  const logout = useCallback(async () => {
    try { await api("/auth/web/logout", { method: "POST", body: undefined, query: undefined }); } catch { /* already gone */ }
    setAccessToken(null); setUser(null); setMust(false);
  }, []);

  const value = useMemo<Ctx>(() => {
    const perms = new Set(user?.permissions || []);
    return {
      user, loading, mustChangePassword, login, logout, clearMustChange: () => setMust(false),
      has: (...p) => p.every((x) => perms.has(x)), hasAny: (...p) => p.some((x) => perms.has(x)),
      mode: user ? modeOf(user.permissions) : "none",
    };
  }, [user, loading, mustChangePassword, login, logout]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
