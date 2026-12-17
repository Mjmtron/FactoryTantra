import { useMemo, useState } from "react";
import { get, patch, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtDate, fmtNum } from "@/lib/utils";

const KINDS: Record<string, string> = { add: "Add stock (incoming)", consume: "Consume (used up)", remove: "Remove", damage: "Damaged", scrap: "Scrap", reserve: "Reserve for work", release: "Release reservation" };
const spec = (r: any) => [r.thickness_mm && `${Number(r.thickness_mm)} mm`, r.length_mm && r.width_mm && `${Number(r.length_mm)} × ${Number(r.width_mm)} mm`].filter(Boolean).join(" · ");

/** Stock list for every item (consumables, gas, wire, ...). Every change is a recorded movement: balances are never typed over. */
export default function Inventory() {
  const { has } = useAuth();
  const canWrite = has("inventory.write");
  const cats = useLoad(() => get<any[]>("/inventory-categories"), []);
  const [cat, setCat] = useState(""); const [low, setLow] = useState(false);
  const l = useLoad(() => get<any[]>("/inventory", { category_id: cat || undefined, low_stock: low || undefined }), [cat, low]);
  const s = useLoad(() => get<any[]>("/inventory/shortages").catch(() => []), []);
  const [dlg, setDlg] = useState<{ kind: "tx" | "adjust" | "edit" | "history" | "new"; item?: any } | null>(null);
  const rows = l.data || [];
  const reload = () => { l.reload(); s.reload(); };
  const nonSheet = (cats.data || []).filter((c) => !c.tracks_sheets);
  const cols = useMemo(() => [
    { key: "name", label: "Item" }, { key: "category", label: "Category" }, { key: "spec", label: "Specification", render: (r: any) => spec(r) || "–", value: (r: any) => spec(r) },
    { key: "storage_location", label: "Location" },
    { key: "quantity", label: "In stock", num: true, render: (r: any) => `${fmtNum(r.quantity, 2)} ${r.unit}` },
    { key: "reserved_quantity", label: "Reserved", num: true, render: (r: any) => fmtNum(r.reserved_quantity, 2) },
    { key: "available_quantity", label: "Available", num: true, render: (r: any) => fmtNum(r.available_quantity, 2) },
    { key: "min_stock", label: "Minimum", num: true, render: (r: any) => fmtNum(r.min_stock, 2) },
    { key: "low_stock", label: "Status", render: (r: any) => (r.low_stock ? <Badge tone="warn">low stock</Badge> : <Badge tone="good">ok</Badge>), value: (r: any) => (r.low_stock ? "low" : "ok") },
    { key: "a", label: "", render: (r: any) => <div className="flex flex-wrap gap-1"><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "history", item: r })}>History</Button>
      {canWrite && <><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "tx", item: r })}>Add / use</Button><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "adjust", item: r })}>Count</Button><Button size="sm" variant="ghost" onClick={() => setDlg({ kind: "edit", item: r })}>Edit</Button></>}</div> },
  ], [canWrite]);
  return <div className="space-y-4"><PageHeader title="Inventory" sub="Stock, consumption and shortages" help="admin-inventory" tutorial="first-inventory-transaction">{canWrite && <Button onClick={() => setDlg({ kind: "new" })}>Add material</Button>}</PageHeader>
    <ErrorNotice error={l.error} />
    {(s.data || []).length > 0 && <Notice kind="warning" title={`${s.data!.length} item(s) at or below their minimum`}>{s.data!.slice(0, 8).map((x: any) => x.name).join(", ")}{s.data!.length > 8 ? " …" : ""}</Notice>}
    <div className="flex flex-wrap items-end gap-3"><Field label="Category"><Select aria-label="Category filter" value={cat} onChange={(e) => setCat(e.target.value)} className="w-52"><option value="">All categories</option>{(cats.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
      <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={low} onChange={(e) => setLow(e.target.checked)} />Low stock only</label></div>
    {l.loading ? <Spinner /> : <DataTable csv="inventory" rows={rows} cols={cols as any} empty="No inventory items match." />}
    <p className="text-xs text-muted-foreground">Stock value is not shown: this system does not store unit prices on stock items, and it will not guess them. Sheet stock is managed under Sheet Management.</p>
    {dlg?.kind === "new" && <NewItem cats={nonSheet} onClose={() => setDlg(null)} onDone={() => { setDlg(null); reload(); }} />}
    {dlg?.kind === "tx" && <TxDialog item={dlg.item} onClose={() => setDlg(null)} onDone={() => { setDlg(null); reload(); }} />}
    {dlg?.kind === "adjust" && <AdjustDialog item={dlg.item} onClose={() => setDlg(null)} onDone={() => { setDlg(null); reload(); }} />}
    {dlg?.kind === "edit" && <EditDialog item={dlg.item} onClose={() => setDlg(null)} onDone={() => { setDlg(null); reload(); }} />}
    {dlg?.kind === "history" && <HistoryDialog item={dlg.item} onClose={() => setDlg(null)} />}</div>;
}

function Shell({ title, desc, onClose, children, a }: { title: string; desc?: string; onClose: () => void; children: React.ReactNode; a?: any }) {
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title={title} description={desc} className="w-[min(96vw,640px)]">{a?.error && <Notice kind="error">{a.error}</Notice>}{children}</DialogContent></Dialog>;
}

function NewItem({ cats, onClose, onDone }: { cats: any[]; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ category_id: "", name: "", unit: "pcs", storage_location: "", min_stock: "0", opening_quantity: "0" });
  const a = useAction();
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post("/inventory", { ...f, category_id: Number(f.category_id), min_stock: Number(f.min_stock), opening_quantity: Number(f.opening_quantity) })); if (r) onDone(); };
  return <Shell title="Add material" desc="A new stock item. The opening quantity is recorded as the first movement." onClose={onClose} a={a}><form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
    <Field label="Category"><Select required value={f.category_id} onChange={set("category_id")}><option value="">Choose…</option>{cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
    <Field label="Name"><Input required value={f.name} onChange={set("name")} /></Field>
    <Field label="Unit (kg, pcs, cylinder…)"><Input required value={f.unit} onChange={set("unit")} /></Field>
    <Field label="Storage location"><Input value={f.storage_location} onChange={set("storage_location")} /></Field>
    <Field label="Minimum stock (alert level)"><Input type="number" min="0" step="any" value={f.min_stock} onChange={set("min_stock")} /></Field>
    <Field label="Opening quantity"><Input type="number" min="0" step="any" value={f.opening_quantity} onChange={set("opening_quantity")} /></Field>
    <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Add</Button></div></form></Shell>;
}

function TxDialog({ item, onClose, onDone }: { item: any; onClose: () => void; onDone: () => void }) {
  const [kind, setKind] = useState("add"); const [qty, setQty] = useState(""); const [note, setNote] = useState(""); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/inventory/${item.id}/transactions`, { kind, quantity: Number(qty), note })); if (r) onDone(); };
  return <Shell title={`${item.name}: stock movement`} desc={`In stock now: ${fmtNum(item.quantity, 2)} ${item.unit}`} onClose={onClose} a={a}><form onSubmit={submit} className="space-y-3">
    <Field label="What happened"><Select value={kind} onChange={(e) => setKind(e.target.value)}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
    <Field label={`Quantity (${item.unit})`}><Input required type="number" min="0" step="any" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
    <Field label="Note (delivery, job number…)"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={!qty}>Record</Button></div></form></Shell>;
}

function AdjustDialog({ item, onClose, onDone }: { item: any; onClose: () => void; onDone: () => void }) {
  const [target, setTarget] = useState(""); const [reason, setReason] = useState(""); const a = useAction();
  const diff = target === "" ? null : Number(target) - Number(item.quantity);
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/inventory/${item.id}/adjust`, { new_quantity: Number(target), reason })); if (r) onDone(); };
  return <Shell title={`${item.name}: stock count`} desc="Enter what is really on the shelf. The difference is recorded as a correction with your reason; the old balance stays in the history." onClose={onClose} a={a}><form onSubmit={submit} className="space-y-3">
    <p className="text-sm">System says: <strong>{fmtNum(item.quantity, 2)} {item.unit}</strong></p>
    <Field label="Counted quantity"><Input required type="number" min="0" step="any" value={target} onChange={(e) => setTarget(e.target.value)} /></Field>
    {diff !== null && <p className="text-sm">{diff === 0 ? "No difference." : `Correction: ${diff > 0 ? "+" : ""}${fmtNum(diff, 2)} ${item.unit}`}</p>}
    <Field label="Reason (required)"><Input required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. monthly stock count" /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={target === "" || diff === 0 || reason.trim().length < 3}>Record correction</Button></div></form></Shell>;
}

function EditDialog({ item, onClose, onDone }: { item: any; onClose: () => void; onDone: () => void }) {
  const [name, setName] = useState(item.name); const [unit, setUnit] = useState(item.unit); const [min, setMin] = useState(String(Number(item.min_stock))); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => patch(`/inventory/${item.id}`, { name, unit, min_stock: Number(min) })); if (r) onDone(); };
  return <Shell title={`Edit ${item.name}`} desc="Quantities can't be edited here, only through recorded movements or a stock count." onClose={onClose} a={a}><form onSubmit={submit} className="space-y-3">
    <Field label="Name"><Input required value={name} onChange={(e) => setName(e.target.value)} /></Field><Field label="Unit"><Input required value={unit} onChange={(e) => setUnit(e.target.value)} /></Field>
    <Field label="Minimum stock (alert level)"><Input type="number" min="0" step="any" value={min} onChange={(e) => setMin(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Save</Button></div></form></Shell>;
}

export function HistoryDialog({ item, onClose }: { item: any; onClose: () => void }) {
  const h = useLoad(() => get<any[]>(`/inventory/${item.id}/history`), [item.id]);
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title={`${item.name || item.material}: history`} description="Every movement, newest first. Nothing here can be edited." className="w-[min(96vw,860px)]">
    {h.loading ? <Spinner /> : <div className="max-h-[60vh] overflow-auto"><table className="w-full text-left text-xs"><thead className="sticky top-0 bg-background text-muted-foreground"><tr><th className="py-1">When</th><th>Type</th><th className="text-right">Change</th><th className="text-right">Balance</th><th>Note</th></tr></thead>
      <tbody>{(h.data || []).map((t) => <tr key={t.id} className="border-t"><td className="py-1">{fmtDate(t.created_at, true)}</td><td>{String(t.kind).replace(/_/g, " ")}</td><td className="text-right tabular-nums">{Number(t.qty_delta) > 0 ? "+" : ""}{fmtNum(t.qty_delta, 2)}</td><td className="text-right tabular-nums">{fmtNum(t.qty_after, 2)}</td><td>{t.note || ""}</td></tr>)}</tbody></table></div>}</DialogContent></Dialog>;
}
