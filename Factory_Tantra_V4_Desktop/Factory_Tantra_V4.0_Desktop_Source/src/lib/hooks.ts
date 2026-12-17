import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const reload = useCallback(async () => {
    const id = ++seq.current;
    setLoading(true);
    try { const d = await fn(); if (id === seq.current) { setData(d); setError(null); } }
    catch (e) { if (id === seq.current) setError(e instanceof ApiError ? e : new ApiError(0, String(e))); }
    finally { if (id === seq.current) setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}

/** Run an action with busy/error/success state (used by every write button). */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ok, setOk] = useState<string | null>(null);
  const run = useCallback(async <T,>(fn: () => Promise<T>, success?: string): Promise<T | undefined> => {
    setBusy(true); setError(null); setOk(null);
    try { const r = await fn(); if (success) setOk(success); return r; }
    catch (e) { setError(e instanceof ApiError ? e.message + (e.requestId ? ` (request ${e.requestId})` : "") : String(e)); return undefined; }
    finally { setBusy(false); }
  }, []);
  return { busy, error, ok, run, clear: () => { setError(null); setOk(null); } };
}

export function useTheme() {
  const [dark, setDark] = useState(() => (localStorage.getItem("tt.theme") ?? "dark") === "dark");
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); localStorage.setItem("tt.theme", dark ? "dark" : "light"); }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}
