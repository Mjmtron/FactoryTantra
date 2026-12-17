/** API client for the FastAPI backend (same origin).
 *  Session design (matches the server's /auth/web/* endpoints):
 *   - the refresh token is an HttpOnly, SameSite=Strict cookie that JavaScript can never read;
 *   - the short-lived access token lives only in memory (a page reload re-obtains it from the cookie);
 *   - every cookie-using call carries X-Tantra-Web: 1, which a cross-site request cannot set (CSRF defence). */
export const CLIENT_VERSION = "4.3.0";

export class ApiError extends Error {
  status: number;
  requestId?: string;
  /** The parsed JSON error body (FastAPI puts structured details under `detail`). */
  data?: any;
  constructor(status: number, message: string, requestId?: string, data?: any) {
    super(message);
    this.status = status;
    this.requestId = requestId;
    this.data = data;
  }
}

let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;
let onSessionLost: (() => void) | null = null;

export const setAccessToken = (t: string | null) => { accessToken = t; };
export const hasAccessToken = () => accessToken !== null;
export const setSessionLostHandler = (fn: (() => void) | null) => { onSessionLost = fn; };

const baseHeaders = (): Record<string, string> => ({ "X-Client-Platform": "desktop", "X-Client-Version": CLIENT_VERSION });

function detailText(body: any, fallback: string): string {
  const d = body?.detail;
  if (typeof d === "string") return d;
  if (d && typeof d === "object" && !Array.isArray(d) && typeof d.message === "string") return d.message;
  if (Array.isArray(d)) return d.map((x) => `${(x.loc || []).slice(1).join(".") || "input"}: ${x.msg}`).join("; ");
  return fallback;
}

export async function refreshSession(): Promise<boolean> {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    try {
      const r = await fetch("/auth/web/refresh", { method: "POST", headers: { ...baseHeaders(), "X-Tantra-Web": "1" }, credentials: "same-origin" });
      if (!r.ok) return false;
      const j = await r.json();
      accessToken = j.access_token;
      return true;
    } catch {
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

type Opts = { method?: string; body?: unknown; form?: FormData; query?: Record<string, string | number | boolean | undefined | null>; raw?: boolean };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const q = opts.query ? "?" + Object.entries(opts.query).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&") : "";
  const send = () => {
    const h: Record<string, string> = { ...baseHeaders() };
    if (path.startsWith("/auth/web/")) h["X-Tantra-Web"] = "1";   // CSRF defence: required by the server for every cookie-based call, including logout
    if (accessToken) h.Authorization = `Bearer ${accessToken}`;
    let body: BodyInit | undefined;
    if (opts.form) body = opts.form;
    else if (opts.body !== undefined) { h["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
    return fetch(path + (q === "?" ? "" : q), { method: opts.method || (body ? "POST" : "GET"), headers: h, body, credentials: "same-origin" });
  };
  let r: Response;
  try { r = await send(); } catch { throw new ApiError(0, "Cannot reach the server. Check the connection (Tailscale, server running)."); }
  if (r.status === 401 && !path.startsWith("/auth/web/")) {
    if (await refreshSession()) r = await send();
    else { accessToken = null; onSessionLost?.(); }
  }
  const rid = r.headers.get("X-Request-ID") || undefined;
  if (!r.ok) {
    let body: any = null;
    try { body = await r.json(); } catch { /* not JSON */ }
    const msg = detailText(body, r.status >= 500 ? "The server hit an error." : `Request failed (${r.status})`);
    throw new ApiError(r.status, msg, body?.request_id || rid, body);
  }
  if (opts.raw) return r as unknown as T;
  if (r.status === 204) return undefined as T;
  const ct = r.headers.get("content-type") || "";
  return (ct.includes("json") ? await r.json() : await r.text()) as T;
}

export async function download(path: string, filename: string): Promise<void> {
  const r = await api<Response>(path, { raw: true });
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

/** Authenticated blob URL (for the PDF preview iframe: an <iframe src> cannot carry the Authorization header). */
export async function blobUrl(path: string): Promise<string> {
  const r = await api<Response>(path, { raw: true });
  return URL.createObjectURL(await r.blob());
}

export const get = <T = any>(p: string, query?: Opts["query"]) => api<T>(p, { query });
export const post = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "POST", body: body ?? {} });
export const put = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "PUT", body: body ?? {} });
export const patch = <T = any>(p: string, body?: unknown) => api<T>(p, { method: "PATCH", body: body ?? {} });
export const del = <T = any>(p: string) => api<T>(p, { method: "DELETE" });
