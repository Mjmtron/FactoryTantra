import { useState } from "react";
import { api, download, get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Notice, Select, Spinner, Tabs } from "@/components/ui";
import { AutoTable } from "@/components/AutoTable";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtBytes, fmtDate, fmtMoney, fmtNum } from "@/lib/utils";
import { ProgressBar } from "./Orders";

function Simple({ title, sub, help, path, query, csv, hide, empty }: { title: string; sub?: string; help?: string; path: string; query?: any; csv: string; hide?: string[]; empty?: string }) {
  const l = useLoad(() => get<any>(path, query), [path, JSON.stringify(query)]);
  const rows = Array.isArray(l.data) ? l.data : [];
  return <div><PageHeader title={title} sub={sub} help={help} /><ErrorNotice error={l.error} />{l.loading ? <Spinner /> : rows.length ? <AutoTable rows={rows} csv={csv} hide={hide} /> : <p className="py-6 text-center text-sm text-muted-foreground">{empty || "Nothing to show."}</p>}</div>;
}

export const Departments = () => <Simple title="Departments" sub="Production departments" help="admin-departments" path="/departments" csv="departments" />;
export const Machines = () => <Simple title="Machines" sub="Status, faults and maintenance" help="admin-machines" path="/machines" csv="machines" />;
export const Notifications = () => {
  const l = useLoad(() => get<any[]>("/notifications"), []);
  const a = useAction();
  const readAll = async () => { await a.run(() => post("/notifications/read-all")); l.reload(); };
  return <div><PageHeader title="Notifications" help="owner-notifications"><Button variant="outline" onClick={readAll}>Mark all read</Button></PageHeader><ErrorNotice error={l.error || a.error} />
    {l.loading ? <Spinner /> : <ul className="space-y-2" aria-label="Notifications">{(l.data || []).length === 0 && <li className="text-sm text-muted-foreground">You have no notifications.</li>}
      {(l.data || []).map((n: any) => <li key={n.id} className={"rounded-md border p-3 text-sm " + (n.is_read ? "opacity-70" : "")}><div className="flex justify-between"><strong>{n.title}</strong><span className="text-xs text-muted-foreground">{fmtDate(n.created_at, true)}</span></div><p className="text-muted-foreground">{n.body}</p></li>)}</ul>}</div>;
};

export function Inventory() {
  const { has } = useAuth();
  const l = useLoad(() => get<any[]>("/inventory"), []);
  const s = useLoad(() => get<any[]>("/inventory/shortages").catch(() => []), []);
  const [tx, setTx] = useState<{ item: any; kind: string } | null>(null);
  const [qty, setQty] = useState(""); const [note, setNote] = useState("");
  const a = useAction();
  const submit = async () => { const r = await a.run(() => post(`/inventory/${tx!.item.id}/transactions`, { kind: tx!.kind, quantity: Number(qty), note }), "Transaction recorded."); if (r) { setTx(null); setQty(""); setNote(""); l.reload(); s.reload(); } };
  return (
    <div className="space-y-4"><PageHeader title="Inventory" sub="Stock, consumption and shortages" help="admin-inventory" tutorial="first-inventory-transaction" />
      <ErrorNotice error={l.error || a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      {(s.data || []).length > 0 && <Notice kind="warning" title={`${s.data!.length} item(s) short`}>{s.data!.slice(0, 5).map((x: any) => x.name || x.item).join(", ")}</Notice>}
      {l.loading ? <Spinner /> : <DataTable csv="inventory" rows={l.data || []} empty="No inventory items yet."
        cols={[{ key: "name", label: "Item" }, { key: "category", label: "Category" }, { key: "quantity", label: "In stock", num: true, render: (r) => fmtNum(r.quantity, 2) }, { key: "unit", label: "Unit" }, { key: "available_quantity", label: "Available", num: true, render: (r) => fmtNum(r.available_quantity, 2) }, { key: "min_stock", label: "Minimum", num: true },
          { key: "low_stock", label: "", render: (r) => (r.low_stock ? <Badge tone="warn">low stock</Badge> : null), value: (r) => (r.low_stock ? "low" : "") },
          ...(has("inventory.write") ? [{ key: "a", label: "", render: (r: any) => <div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => setTx({ item: r, kind: "add" })}>Add</Button><Button size="sm" variant="outline" onClick={() => setTx({ item: r, kind: "consume" })}>Consume</Button></div> }] : [])]} />}
      {tx && <Card><CardHeader><CardTitle>{tx.kind === "add" ? "Add stock" : "Consume"}: {tx.item.name}</CardTitle></CardHeader><CardContent className="flex flex-wrap items-end gap-2">
        <Field label="Quantity"><Input type="number" min="0" step="any" value={qty} onChange={(e) => setQty(e.target.value)} /></Field><Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        <Button onClick={submit} loading={a.busy} disabled={!qty}>Record</Button><Button variant="outline" onClick={() => setTx(null)}>Cancel</Button></CardContent></Card>}
    </div>
  );
}

export function Sheets() {
  const l = useLoad(() => get<any>("/sheet-inventory"), []);
  const rows = Array.isArray(l.data) ? l.data : l.data?.items || l.data?.sheets || [];
  return <div><PageHeader title="Sheet Management" sub="Sheet stock by material, thickness and size" help="admin-sheets" /><ErrorNotice error={l.error} />{l.loading ? <Spinner /> : rows.length ? <AutoTable rows={rows} csv="sheets" /> : <p className="py-6 text-center text-sm text-muted-foreground">No sheet stock recorded yet.</p>}</div>;
}

export function Quality() {
  const [tab, setTab] = useState("anomalies");
  const path = { anomalies: "/anomalies", rework: "/rework", corrections: "/corrections" }[tab as "anomalies"];
  const l = useLoad(() => get<any[]>(path), [path]);
  return <div className="space-y-3"><PageHeader title="Quality Control" sub="Anomalies, rework and corrections" help="admin-quality" />
    <Tabs value={tab} onChange={setTab} tabs={[{ id: "anomalies", label: "Anomalies" }, { id: "rework", label: "Rework" }, { id: "corrections", label: "Corrections" }]} />
    <ErrorNotice error={l.error} />{l.loading ? <Spinner /> : (l.data || []).length ? <AutoTable rows={l.data!} csv={tab} /> : <p className="py-6 text-center text-sm text-muted-foreground">Nothing open here.</p>}</div>;
}

export function Workflow() {
  const l = useLoad(() => get<any[]>("/tasks", { limit: 500 }), []);
  const cols = ["not_started", "assigned", "in_progress", "on_hold", "blocked", "completed"];
  const by = (s: string) => (l.data || []).filter((t) => t.status === s);
  return <div><PageHeader title="Production Workflow" sub="Every process step by status" help="admin-workflow" /><ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : <div className="grid gap-3 lg:grid-cols-3 2xl:grid-cols-6">{cols.map((c) => <Card key={c}><CardHeader><CardTitle>{c.replace("_", " ")}</CardTitle><Badge>{by(c).length}</Badge></CardHeader><CardContent className="space-y-2">
      {by(c).slice(0, 30).map((t: any) => <div key={t.id} className="rounded border p-2 text-xs"><p className="font-medium">{t.process}</p><p className="text-muted-foreground">{t.component || `Component ${t.component_id ?? ""}`} · {fmtNum(t.completed_qty)}/{fmtNum(t.effective_required)}</p></div>)}
      {by(c).length === 0 && <p className="text-xs text-muted-foreground">None</p>}</CardContent></Card>)}</div>}</div>;
}

export function QrLabels() {
  const orders = useLoad(() => get<any[]>("/orders"), []);
  const [oid, setOid] = useState("");
  const a = useAction();
  const make = async () => { await a.run(async () => { const r = await api<Response>(`/orders/${oid}/labels/pdf`, { method: "POST", body: { duplicate_policy: "skip" }, raw: true }); const u = URL.createObjectURL(await r.blob()); const el = document.createElement("a"); el.href = u; el.download = `labels-order-${oid}.pdf`; el.click(); }, "Label sheet downloaded."); };
  return <div className="space-y-3"><PageHeader title="QR Labels" sub="Print part labels workers scan to open a task" help="admin-qr-labels" /><ErrorNotice error={a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
    <div className="flex items-end gap-2"><Field label="Order"><Select value={oid} onChange={(e) => setOid(e.target.value)}><option value="">Choose an order…</option>{(orders.data || []).map((o) => <option key={o.id} value={o.id}>{o.order_number} · {o.company}</option>)}</Select></Field>
      <Button onClick={make} disabled={!oid} loading={a.busy}>Generate label PDF</Button></div></div>;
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

export function Profitability() {
  const l = useLoad(() => get<any>("/owner/finance/profitability"), []);
  const rows = Array.isArray(l.data) ? l.data : l.data?.orders || [];
  return <div className="space-y-3"><PageHeader title="Profitability" sub="Actual versus estimated cost by order" help="owner-profitability" /><ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : <>{l.data?.note && <Notice kind="info">{l.data.note}</Notice>}{rows.length ? <AutoTable rows={rows} csv="profitability" /> : <p className="text-sm text-muted-foreground">No priced orders yet. Enter an order price and costs to see profit here.</p>}</>}</div>;
}

export function Storage() {
  const d = useLoad(() => get<any>("/storage/dashboard"), []);
  const b = useLoad(() => get<any>("/storage/backups").catch(() => null), []);
  const x = d.data;
  return <div className="space-y-3"><PageHeader title="Storage Management" sub="Disk use, backups and clean-up" help="admin-storage" /><ErrorNotice error={d.error} />
    {d.loading ? <Spinner /> : x && <Card><CardContent className="p-4"><pre className="max-h-72 overflow-auto text-xs text-muted-foreground">{JSON.stringify(x, null, 2).slice(0, 3000)}</pre></CardContent></Card>}
    {Array.isArray(b.data?.backups) && <Card><CardHeader><CardTitle>Backups</CardTitle></CardHeader><CardContent><DataTable rows={b.data.backups} rowKey={(r) => r.name + (r.location || "")} cols={[{ key: "name", label: "Backup" }, { key: "created", label: "Created", render: (r) => fmtDate(r.created, true) }, { key: "bytes", label: "Size", render: (r) => fmtBytes(r.bytes) }]} /></CardContent></Card>}</div>;
}

export function Audit() {
  const [q, setQ] = useState("");
  const l = useLoad(() => get<any>("/audit", { limit: 300, action: q }), [q]);
  const rows = Array.isArray(l.data) ? l.data : l.data?.items || [];
  return <div className="space-y-3"><PageHeader title="Audit Logs" sub="Who did what, and when" help="owner-audit" />
    <Input aria-label="Filter by action" placeholder="Filter by action (e.g. user.delete)" className="max-w-sm" onChange={(e) => setQ(e.target.value)} />
    <ErrorNotice error={l.error} />{l.loading ? <Spinner /> : <AutoTable rows={rows} csv="audit" max={8} />}</div>;
}
export const unused = { fmtMoney, ProgressBar, download };
