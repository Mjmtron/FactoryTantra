import { useEffect, useState } from "react";
import { ApiError, api, download, get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Notice, Select, Spinner, Tabs } from "@/components/ui";
import { AutoTable } from "@/components/AutoTable";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtBytes, fmtDate, fmtMoney, fmtNum } from "@/lib/utils";
import { ProgressBar } from "./Orders";
import { TaskAccessDialog } from "./TaskAccess";

function Simple({ title, sub, help, path, query, csv, hide, empty }: { title: string; sub?: string; help?: string; path: string; query?: any; csv: string; hide?: string[]; empty?: string }) {
  const l = useLoad(() => get<any>(path, query), [path, JSON.stringify(query)]);
  const rows = Array.isArray(l.data) ? l.data : [];
  return <div><PageHeader title={title} sub={sub} help={help} /><ErrorNotice error={l.error} />{l.loading ? <Spinner /> : rows.length ? <AutoTable rows={rows} csv={csv} hide={hide} /> : <p className="py-6 text-center text-sm text-muted-foreground">{empty || "Nothing to show."}</p>}</div>;
}

export function Workflow() {
  const l = useLoad(() => get<any[]>("/tasks", { limit: 500 }), []);
  const { has } = useAuth();
  const [access, setAccess] = useState<any | null>(null);
  const cols = ["not_started", "assigned", "in_progress", "on_hold", "blocked", "completed"];
  const by = (s: string) => (l.data || []).filter((t) => t.status === s);
  return <div><PageHeader title="Production Workflow" sub="Every process step by status" help="admin-workflow" /><ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : <div className="grid gap-3 lg:grid-cols-3 2xl:grid-cols-6">{cols.map((c) => <Card key={c}><CardHeader><CardTitle>{c.replace("_", " ")}</CardTitle><Badge>{by(c).length}</Badge></CardHeader><CardContent className="space-y-2">
      {by(c).slice(0, 30).map((t: any) => <div key={t.id} className="rounded border p-2 text-xs"><p className="font-medium">{t.process}</p><p className="text-muted-foreground">{t.component || `Component ${t.component_id ?? ""}`} · {fmtNum(t.completed_qty)}/{fmtNum(t.effective_required)}</p>
        {(t.extra_departments || []).length > 0 && <p className="mt-1"><Badge tone="info">+ {(t.extra_departments as string[]).join(", ")}</Badge></p>}
        {has("tasks.assign") && t.status !== "completed" && t.status !== "cancelled" && <Button size="sm" variant="ghost" className="mt-1 h-6 px-1 text-xs" onClick={() => setAccess(t)}>Departments</Button>}</div>)}
      {by(c).length === 0 && <p className="text-xs text-muted-foreground">None</p>}</CardContent></Card>)}</div>}
    <TaskAccessDialog task={access} onClose={() => setAccess(null)} onChanged={l.reload} /></div>;
}

export function QrLabels() {
  const orders = useLoad(() => get<any[]>("/orders"), []);
  const [oid, setOid] = useState("");
  const a = useAction();
  const [dups, setDups] = useState<any[] | null>(null);
  const make = async (policy: "ask" | "separate" | "merge" = "ask") => {
    setDups(null);
    await a.run(async () => {
      let r: Response;
      try { r = await api<Response>(`/orders/${oid}/labels/pdf`, { method: "POST", body: { duplicate_policy: policy }, raw: true }); }
      catch (e) {
        const d = e instanceof ApiError ? e.data?.detail : null;
        if (e instanceof ApiError && e.status === 409 && d?.code === "duplicate_drawing_numbers") { setDups(d.duplicates || []); return; }   // the user decides; nothing is merged silently
        throw e;
      }
      const u = URL.createObjectURL(await r.blob()); const el = document.createElement("a"); el.href = u; el.download = `labels-order-${oid}.pdf`; el.click();
      setTimeout(() => URL.revokeObjectURL(u), 5000);
    }, "Label sheet downloaded.");
  };
  return <div className="space-y-3"><PageHeader title="QR Labels" sub="Print part labels workers scan to open a task" help="admin-qr-labels" /><ErrorNotice error={a.error} />{a.ok && !dups && <Notice kind="success">{a.ok}</Notice>}
    <div className="flex items-end gap-2"><Field label="Order"><Select value={oid} onChange={(e) => setOid(e.target.value)}><option value="">Choose an order…</option>{(orders.data || []).map((o) => <option key={o.id} value={o.id}>{o.order_number} · {o.company}</option>)}</Select></Field>
      <Button onClick={() => make("ask")} disabled={!oid} loading={a.busy}>Generate label PDF</Button></div>
    {dups && <Notice kind="warning"><p className="mb-2 font-medium">The same drawing number appears more than once in this order. Are they different parts, or one part?</p>
      <ul className="mb-3 list-disc pl-5 text-sm">{dups.map((d) => <li key={d.drawing_number}><strong>{d.drawing_number}</strong>: {d.parts.map((p: any) => `${p.name} (${p.sub_order}, qty ${p.quantity})`).join(" · ")}</li>)}</ul>
      <div className="flex gap-2"><Button onClick={() => make("separate")} loading={a.busy}>Different parts: one label each</Button><Button variant="outline" onClick={() => make("merge")} loading={a.busy}>One part: one shared label</Button></div></Notice>}</div>;
}

export function Reports() {
  const kinds = useLoad(() => get<string[]>("/reports"), []);
  const [kind, setKind] = useState("");
  const data = useLoad(() => (kind ? get<any>(`/reports/${kind}`) : Promise.resolve(null)), [kind]);
  const rows = Array.isArray(data.data) ? data.data : data.data?.rows || data.data?.items || [];
  return <div className="space-y-3"><PageHeader title="Reports" sub="Operational reports from live data" help="owner-reports" />
    <Select aria-label="Report" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Choose a report…</option>{(kinds.data || []).map((k) => <option key={k} value={k}>{k.replace(/-/g, " ")}</option>)}</Select>
    <ErrorNotice error={data.error} />{kind && (data.loading ? <Spinner /> : rows.length ? <AutoTable rows={rows} csv={kind} /> : <p className="text-sm text-muted-foreground">No rows for this report yet.</p>)}</div>;
}

export function Storage() {
  const d = useLoad(() => get<any>("/storage/dashboard"), []);
  const b = useLoad(() => get<any>("/storage/backups").catch(() => null), []);
  const x = d.data;
  return <div className="space-y-3"><PageHeader title="Storage Management" sub="Disk use, backups and clean-up" help="admin-storage" /><ErrorNotice error={d.error} />
    {d.loading ? <Spinner /> : x && <Card><CardContent className="p-4"><pre className="max-h-72 overflow-auto text-xs text-muted-foreground">{JSON.stringify(x, null, 2).slice(0, 3000)}</pre></CardContent></Card>}
    {Array.isArray(b.data?.backups) && <Card><CardHeader><CardTitle>Backups</CardTitle></CardHeader><CardContent><DataTable rows={b.data.backups} rowKey={(r) => r.name + (r.location || "")} cols={[{ key: "name", label: "Backup" }, { key: "created", label: "Created", render: (r) => fmtDate(r.created, true) }, { key: "bytes", label: "Size", render: (r) => fmtBytes(r.bytes) }]} /></CardContent></Card>}</div>;
}

const AUDIT_PAGE = 50;
export function Audit() {
  const [q, setQ] = useState(""); const [dq, setDq] = useState("");
  const [category, setCategory] = useState(""); const [from, setFrom] = useState(""); const [to, setTo] = useState(""); const [userId, setUserId] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => { const t = setTimeout(() => { setDq(q.trim()); setPage(0); }, 300); return () => clearTimeout(t); }, [q]);
  const cats = useLoad(() => get<string[]>("/audit/categories"), []);
  const users = useLoad(() => get<any[]>("/users", { status: "active" }), []);
  const l = useLoad(() => get<any>("/audit/search", { q: dq, category, user_id: userId, date_from: from, date_to: to, limit: AUDIT_PAGE, offset: page * AUDIT_PAGE }), [dq, category, userId, from, to, page]);
  const total = l.data?.total ?? 0; const items: any[] = l.data?.items || []; const pages = Math.max(1, Math.ceil(total / AUDIT_PAGE));
  const reset = (fn: (v: string) => void) => (e: { target: { value: string } }) => { fn(e.target.value); setPage(0); };
  return <div className="space-y-3"><PageHeader title="Audit Logs" sub="Who did what, and when. Read-only: records can never be edited or deleted here." help="owner-audit" />
    <div className="flex flex-wrap items-end gap-2">
      <Field label="Search"><Input aria-label="Search audit log" placeholder="e.g. drawing, mjs, order 123, scan…" className="w-72" value={q} onChange={(e) => setQ(e.target.value)} /></Field>
      <Field label="Category"><Select aria-label="Action category" value={category} onChange={reset(setCategory)}><option value="">All</option>{(cats.data || []).map((c) => <option key={c}>{c}</option>)}</Select></Field>
      <Field label="User"><Select aria-label="User" value={userId} onChange={reset(setUserId)}><option value="">Everyone</option>{(users.data || []).map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select></Field>
      <Field label="From"><Input type="date" aria-label="From date" value={from} onChange={reset(setFrom)} /></Field>
      <Field label="To"><Input type="date" aria-label="To date" value={to} onChange={reset(setTo)} /></Field>
    </div>
    <ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : items.length === 0 ? <p className="py-6 text-center text-sm text-muted-foreground">No audit records match.</p> :
      <div className="overflow-x-auto rounded-md border"><table className="w-full text-sm"><thead className="bg-muted/50 text-left text-xs uppercase tracking-wide text-muted-foreground"><tr>{["ID", "When", "User", "Action", "Entity", "Entity ID", "Details"].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
        <tbody>{items.map((r) => <tr key={r.id} className="border-t align-top"><td className="px-3 py-2 tabular-nums">{r.id}</td><td className="px-3 py-2 whitespace-nowrap">{fmtDate(r.at, true)}</td><td className="px-3 py-2">{r.user || "–"}</td><td className="px-3 py-2 font-mono text-xs">{r.action}</td><td className="px-3 py-2">{r.entity}</td><td className="px-3 py-2">{r.entity_id || "–"}</td><td className="max-w-xs truncate px-3 py-2 text-xs text-muted-foreground" title={JSON.stringify(r.detail)}>{r.detail && Object.keys(r.detail).length ? JSON.stringify(r.detail) : "–"}</td></tr>)}</tbody></table></div>}
    <div className="flex items-center justify-between text-xs text-muted-foreground"><span>{total} record{total === 1 ? "" : "s"}</span>
      <div className="flex items-center gap-2"><Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><span>Page {page + 1} / {pages}</span><Button size="sm" variant="outline" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</Button></div></div></div>;
}
export const unused = { fmtMoney, ProgressBar, download };
