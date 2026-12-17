import { useMemo, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Download } from "lucide-react";
import { Button, Input } from "@/components/ui";
import { cn } from "@/lib/utils";

export type Col<T> = { key: string; label: string; num?: boolean; render?: (row: T) => ReactNode; value?: (row: T) => string | number | null | undefined; hide?: boolean };

/** Searchable, sortable table with CSV export. Search matches every visible column's text. */
export function DataTable<T extends Record<string, any>>({ rows, cols, empty = "Nothing to show.", csv, onRow, pageSize = 50, rowKey }: {
  rows: T[]; cols: Col<T>[]; empty?: string; csv?: string; onRow?: (r: T) => void; pageSize?: number; rowKey?: (r: T, i: number) => string | number;
}) {
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [page, setPage] = useState(0);
  const val = (c: Col<T>, r: T) => (c.value ? c.value(r) : r[c.key]);
  const shown = cols.filter((c) => !c.hide);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    let out = needle ? rows.filter((r) => shown.some((c) => String(val(c, r) ?? "").toLowerCase().includes(needle))) : rows.slice();
    if (sort) { const c = cols.find((x) => x.key === sort.key); if (c) out.sort((a, b) => { const x = val(c, a), y = val(c, b); return (typeof x === "number" && typeof y === "number" ? x - y : String(x ?? "").localeCompare(String(y ?? ""), undefined, { numeric: true })) * sort.dir; }); }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, q, sort]);
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const cur = Math.min(page, pages - 1);
  const view = filtered.slice(cur * pageSize, cur * pageSize + pageSize);

  const exportCsv = () => {
    const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""').replace(/^([=+\-@])/, "'$1")}"`;   // neutralise spreadsheet formulas
    const lines = [shown.map((c) => esc(c.label)).join(","), ...filtered.map((r) => shown.map((c) => esc(val(c, r))).join(","))];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
    a.download = `${csv}.csv`; a.click();
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Input type="search" placeholder="Search…" aria-label="Search table" className="max-w-xs" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
        <span className="text-xs text-muted-foreground">{filtered.length} of {rows.length}</span>
        {csv && <Button variant="outline" size="sm" className="ml-auto" onClick={exportCsv}><Download className="h-3.5 w-3.5" />CSV</Button>}
      </div>
      {!rows.length ? <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p> : (
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr>{shown.map((c) => (
                <th key={c.key} className={cn("cursor-pointer select-none px-3 py-2 font-medium", c.num && "text-right")} onClick={() => setSort((s) => (s?.key === c.key ? { key: c.key, dir: (s.dir * -1) as 1 | -1 } : { key: c.key, dir: 1 }))} aria-sort={sort?.key === c.key ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                  <span className="inline-flex items-center gap-1">{c.label}{sort?.key === c.key && (sort.dir === 1 ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}</span>
                </th>))}</tr>
            </thead>
            <tbody>
              {view.map((r, i) => (
                <tr key={rowKey ? rowKey(r, i) : (r.id ?? i)} className={cn("border-t hover:bg-accent/40", onRow && "cursor-pointer")} onClick={() => onRow?.(r)}>
                  {shown.map((c) => <td key={c.key} className={cn("px-3 py-2 align-top", c.num && "text-right tabular-nums")}>{c.render ? c.render(r) : String(val(c, r) ?? "–")}</td>)}
                </tr>))}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 text-xs">
          <Button variant="outline" size="sm" disabled={cur === 0} onClick={() => setPage(cur - 1)}>Previous</Button>
          <span>Page {cur + 1} / {pages}</span>
          <Button variant="outline" size="sm" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)}>Next</Button>
        </div>
      )}
    </div>
  );
}
