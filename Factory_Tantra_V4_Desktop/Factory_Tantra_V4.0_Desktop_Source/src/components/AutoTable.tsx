import { Badge } from "@/components/ui";
import { DataTable, type Col } from "./DataTable";
import { fmtDate } from "@/lib/utils";

const isDate = (v: unknown) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(v);
const nice = (k: string) => k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/** Table whose columns come from the data itself (primitive fields only). Used for read-only report-style views. */
export function AutoTable({ rows, csv, onRow, max = 10, hide = [] }: { rows: Record<string, any>[]; csv?: string; onRow?: (r: any) => void; max?: number; hide?: string[] }) {
  const sample = rows[0] || {};
  const keys = Object.keys(sample).filter((k) => !hide.includes(k) && (sample[k] === null || ["string", "number", "boolean"].includes(typeof sample[k]))).slice(0, max);
  const cols: Col<any>[] = keys.map((k) => ({ key: k, label: nice(k), num: typeof sample[k] === "number",
    render: (r) => (typeof r[k] === "boolean" ? <Badge tone={r[k] ? "good" : "neutral"}>{r[k] ? "yes" : "no"}</Badge> : isDate(r[k]) ? fmtDate(r[k], true) : typeof r[k] === "number" ? Number(r[k].toLocaleString("en-IN", { maximumFractionDigits: 2 })).toString() : String(r[k] ?? "–")) }));
  return <DataTable rows={rows} cols={cols} csv={csv} onRow={onRow} />;
}
