import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));

export function fmtBytes(b?: number | null): string {
  if (b == null) return "–";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, x = Number(b);
  while (x >= 1024 && i < u.length - 1) { x /= 1024; i++; }
  return `${x.toFixed(i ? 1 : 0)} ${u[i]}`;
}
export function fmtDuration(s?: number | null): string {
  if (s == null) return "–";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
}
export function fmtDate(v?: string | null, withTime = false): string {
  if (!v) return "–";
  const d = new Date(v);
  if (isNaN(d.getTime())) return String(v).slice(0, 10);
  return withTime ? d.toLocaleString() : d.toLocaleDateString();
}
export const fmtNum = (v: unknown, d = 0) => (v == null || v === "" || isNaN(Number(v)) ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d }));
export const fmtMoney = (v: unknown) => (v == null ? "–" : "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2 }));
export const pct = (v: unknown, d = 1) => (v == null ? "–" : (Number(v) * 100).toFixed(d) + "%");
