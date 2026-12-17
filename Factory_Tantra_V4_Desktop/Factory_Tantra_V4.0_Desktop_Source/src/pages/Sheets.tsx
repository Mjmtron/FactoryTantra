import { useState } from "react";
import { get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtNum } from "@/lib/utils";
import { HistoryDialog } from "./Inventory";

const mm = (v: any) => String(Number(v));
const size = (r: any) => `${r.size_name} (${mm(r.length_mm)} × ${mm(r.width_mm)} mm)`;

/** Sheet stock by material, grade, thickness and size. Remaining = in stock; used = consumed or issued, net of returns. All changes are recorded movements. */
export default function Sheets() {
  const { has } = useAuth();
  const canWrite = has("inventory.write");
  const specs = useLoad(() => get<any>("/sheet-inventory/specs"), []);
  const [f, setF] = useState({ material: "", thickness_mm: "", size_id: "", location: "", availability: "" });
  const l = useLoad(() => get<any>("/sheet-inventory", { material: f.material || undefined, thickness_mm: f.thickness_mm || undefined, size_id: f.size_id || undefined, location: f.location || undefined, availability: f.availability || undefined }), [JSON.stringify(f)]);
  const [dlg, setDlg] = useState<{ kind: "add" | "issue" | "return" | "adjust" | "history"; item?: any } | null>(null);
  const groups: any[] = l.data?.groups || [];
  const sp = specs.data;
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });
  const thick = [...new Set((sp?.families || []).flatMap((x: any) => x.grades.flatMap((g: any) => g.thicknesses_mm)).map(Number))].sort((a: any, b: any) => a - b) as number[];
  const done = () => { setDlg(null); l.reload(); };
  const exportCsv = () => {
    const rows = groups.flatMap((g) => g.items.map((r: any) => [g.family, r.grade || "", mm(r.thickness_mm), size(r), r.storage_location, r.available_quantity, r.reserved_quantity, r.used_quantity, r.damaged_quantity, r.quantity, r.min_stock]));
    const csv = [["Material", "Grade", "Thickness mm", "Size", "Location", "Available", "Reserved", "Used", "Damaged", "Remaining", "Minimum"], ...rows].map((r) => r.map((c: any) => `"${String(c).replace(/"/g, '""')}"`).join(",")).join("\n");
    const u = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); const el = document.createElement("a"); el.href = u; el.download = "sheet-stock.csv"; el.click(); setTimeout(() => URL.revokeObjectURL(u), 5000);
  };
  return <div className="space-y-4"><PageHeader title="Sheet Management" sub="Sheet stock by material, thickness and size" help="admin-sheets">{canWrite && <Button onClick={() => setDlg({ kind: "add" })}>Add sheet stock</Button>}<Button variant="outline" onClick={exportCsv} disabled={!groups.length}>Export CSV</Button></PageHeader>
    <ErrorNotice error={l.error || specs.error} />
    <div className="flex flex-wrap items-end gap-3">
      <Field label="Material"><Select aria-label="Material filter" value={f.material} onChange={set("material")} className="w-40"><option value="">All</option>{(sp?.families || []).map((x: any) => <option key={x.family}>{x.family}</option>)}</Select></Field>
      <Field label="Thickness"><Select aria-label="Thickness filter" value={f.thickness_mm} onChange={set("thickness_mm")} className="w-32"><option value="">All</option>{thick.map((t) => <option key={t} value={t}>{t} mm</option>)}</Select></Field>
      <Field label="Sheet size"><Select aria-label="Size filter" value={f.size_id} onChange={set("size_id")} className="w-56"><option value="">All</option>{(sp?.sheet_sizes || []).map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
      <Field label="Location"><Select aria-label="Location filter" value={f.location} onChange={set("location")} className="w-40"><option value="">All</option>{(sp?.locations || []).map((x: string) => <option key={x}>{x}</option>)}</Select></Field>
      <Field label="Availability"><Select aria-label="Availability filter" value={f.availability} onChange={set("availability")} className="w-36"><option value="">All</option><option value="in_stock">In stock</option><option value="low_stock">Low stock</option><option value="out_of_stock">Out of stock</option></Select></Field></div>
    {l.loading ? <Spinner /> : groups.length === 0 ? <Notice kind="info" title="No sheet stock found">{canWrite ? "Use “Add sheet stock” to record a delivery." : "Nothing matches these filters."}</Notice> :
      groups.map((g) => <section key={g.family} className="rounded-md border"><header className="flex flex-wrap items-center justify-between gap-2 border-b bg-muted/40 px-3 py-2"><h3 className="font-medium">{g.family}</h3>
        <p className="text-xs text-muted-foreground">Remaining {fmtNum(g.totals.quantity, 0)} · available {fmtNum(g.totals.available_quantity, 0)} · reserved {fmtNum(g.totals.reserved_quantity, 0)} · used {fmtNum(g.totals.used_quantity, 0)} sheets · {fmtNum(g.totals.total_weight_kg, 1)} kg</p></header>
        <div className="overflow-x-auto"><table className="w-full text-left text-sm" aria-label={`${g.family} stock`}><thead className="text-xs uppercase text-muted-foreground"><tr>{["Grade", "Thickness", "Size", "Location", "Available", "Reserved", "Used", "Damaged", "Remaining", ""].map((h) => <th key={h} className="px-3 py-1.5 font-medium">{h}</th>)}</tr></thead>
          <tbody>{g.items.map((r: any) => <tr key={r.item_id} className="border-t"><td className="px-3 py-1.5">{r.grade || r.material}{r.low_stock && <Badge tone="warn" className="ml-2">low</Badge>}</td><td className="px-3">{mm(r.thickness_mm)} mm</td><td className="px-3">{size(r)}</td><td className="px-3">{r.storage_location || "–"}</td>
            <td className="px-3 tabular-nums">{fmtNum(r.available_quantity, 0)}</td><td className="px-3 tabular-nums">{fmtNum(r.reserved_quantity, 0)}</td><td className="px-3 tabular-nums">{fmtNum(r.used_quantity, 0)}</td><td className="px-3 tabular-nums">{fmtNum(r.damaged_quantity, 0)}</td><td className="px-3 font-medium tabular-nums">{fmtNum(r.quantity, 0)}</td>
            <td className="px-3 text-right"><div className="flex justify-end gap-1"><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "history", item: r })}>History</Button>{canWrite && <><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "issue", item: r })}>Issue</Button><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "return", item: r })}>Return</Button><Button size="sm" variant="ghost" onClick={() => setDlg({ kind: "adjust", item: r })}>Count</Button></>}</div></td></tr>)}</tbody></table></div></section>)}
    <p className="text-xs text-muted-foreground">Standard sizes are 4 × 8 ft and 5 × 10 ft; other sizes can be entered when adding stock. Used = consumed by production or issued to a department, minus returns. Allocation for an order is made from the order’s material reservation.</p>
    {dlg?.kind === "add" && sp && <AddStock sp={sp} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "issue" && <IssueReturn mode="issue" item={dlg.item} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "return" && <IssueReturn mode="return" item={dlg.item} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "adjust" && <Adjust item={dlg.item} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "history" && <HistoryDialog item={{ id: dlg.item.item_id, name: `${dlg.item.family} ${dlg.item.grade || ""} ${mm(dlg.item.thickness_mm)} mm` }} onClose={() => setDlg(null)} />}</div>;
}

function Shell({ title, desc, onClose, a, children }: { title: string; desc?: string; onClose: () => void; a: any; children: React.ReactNode }) {
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title={title} description={desc} className="w-[min(96vw,640px)]">{a.error && <Notice kind="error">{a.error}</Notice>}{children}</DialogContent></Dialog>;
}

function AddStock({ sp, onClose, onDone }: { sp: any; onClose: () => void; onDone: () => void }) {
  const grades = sp.families.flatMap((x: any) => x.grades.map((g: any) => ({ ...g, family: x.family })));
  const [mid, setMid] = useState(""); const [th, setTh] = useState(""); const [sz, setSz] = useState(String(sp.sheet_sizes[0]?.id ?? "custom"));
  const [len, setLen] = useState(""); const [wid, setWid] = useState(""); const [qty, setQty] = useState(""); const [loc, setLoc] = useState("Main Store");
  const [sup, setSup] = useState(""); const [ref, setRef] = useState(""); const [min, setMin] = useState(""); const [note, setNote] = useState("");
  const a = useAction();
  const g = grades.find((x: any) => String(x.material_id) === mid);
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const body: any = { material_id: Number(mid), thickness_mm: Number(th), quantity: Number(qty), location: loc, supplier: sup, purchase_reference: ref, note };
    if (sz === "custom") { body.length_mm = Number(len); body.width_mm = Number(wid); } else body.sheet_size_id = Number(sz);
    if (min !== "") body.min_stock = Number(min);
    const r = await a.run(() => post("/sheet-inventory/stock", body)); if (r) onDone(); };
  return <Shell title="Add sheet stock" desc="Record a delivery. It adds to the existing stock of the same material, thickness, size and location." onClose={onClose} a={a}><form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
    <datalist id="th-list">{(g?.thicknesses_mm || []).map((t: any) => <option key={t} value={Number(t)} />)}</datalist><datalist id="loc-list">{(sp.locations || []).map((x: string) => <option key={x} value={x} />)}</datalist>
    <Field label="Material and grade"><Select required value={mid} onChange={(e) => { setMid(e.target.value); setTh(""); }}><option value="">Choose…</option>{grades.map((x: any) => <option key={x.material_id} value={x.material_id}>{x.name}</option>)}</Select></Field>
    <Field label={g ? `Thickness (allowed ${g.min_thickness_mm ?? "?"}–${g.max_thickness_mm ?? "?"} mm)` : "Thickness (mm)"}><Input required list="th-list" type="number" step="any" min="0" value={th} onChange={(e) => setTh(e.target.value)} /></Field>
    <Field label="Sheet size"><Select value={sz} onChange={(e) => setSz(e.target.value)}>{sp.sheet_sizes.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}<option value="custom">Other size…</option></Select></Field>
    {sz === "custom" ? <div className="grid grid-cols-2 gap-2"><Field label="Length (mm)"><Input required type="number" min="1" step="any" value={len} onChange={(e) => setLen(e.target.value)} /></Field><Field label="Width (mm)"><Input required type="number" min="1" step="any" value={wid} onChange={(e) => setWid(e.target.value)} /></Field></div> : <div />}
    <Field label="Quantity (sheets)"><Input required type="number" min="1" step="1" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
    <Field label="Storage location"><Input required list="loc-list" value={loc} onChange={(e) => setLoc(e.target.value)} /></Field>
    <Field label="Supplier"><Input value={sup} onChange={(e) => setSup(e.target.value)} /></Field><Field label="Purchase / delivery reference"><Input value={ref} onChange={(e) => setRef(e.target.value)} /></Field>
    <Field label="Minimum stock (alert level, optional)"><Input type="number" min="0" value={min} onChange={(e) => setMin(e.target.value)} /></Field><Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
    <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={!mid || !th || !qty}>Add stock</Button></div></form></Shell>;
}

function IssueReturn({ mode, item, onClose, onDone }: { mode: "issue" | "return"; item: any; onClose: () => void; onDone: () => void }) {
  const depts = useLoad(() => get<any[]>("/departments", { include_inactive: false }), []);
  const [dept, setDept] = useState(""); const [qty, setQty] = useState(""); const [purpose, setPurpose] = useState(mode === "return" ? "Returned to store" : ""); const [order, setOrder] = useState("");
  const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const body: any = { item_id: item.item_id, quantity: Number(qty), department_id: Number(dept), purpose }; if (order) body.order_id = Number(order);
    const r = await a.run(() => post(`/sheet-inventory/${mode}`, body)); if (r) onDone(); };
  return <Shell title={`${mode === "issue" ? "Issue sheets to a department" : "Return sheets to the store"}`} desc={`${mm(item.thickness_mm)} mm ${item.grade || item.material}, ${size(item)}. In stock: ${fmtNum(item.quantity, 0)}`} onClose={onClose} a={a}><form onSubmit={submit} className="space-y-3">
    <Field label="Department"><Select required value={dept} onChange={(e) => setDept(e.target.value)}><option value="">Choose…</option>{(depts.data || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
    <Field label="Quantity (sheets)"><Input required type="number" min="1" step="1" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
    <Field label="Order id (optional, links the sheets to an order)"><Input type="number" min="1" value={order} onChange={(e) => setOrder(e.target.value)} /></Field>
    <Field label={mode === "issue" ? "Purpose (required)" : "Note"}><Input required={mode === "issue"} minLength={mode === "issue" ? 3 : 0} value={purpose} onChange={(e) => setPurpose(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={!dept || !qty || (mode === "issue" && purpose.trim().length < 3)}>{mode === "issue" ? "Issue" : "Return"}</Button></div></form></Shell>;
}

function Adjust({ item, onClose, onDone }: { item: any; onClose: () => void; onDone: () => void }) {
  const [target, setTarget] = useState(""); const [reason, setReason] = useState(""); const a = useAction();
  const diff = target === "" ? null : Number(target) - Number(item.quantity);
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/sheet-inventory/${item.item_id}/adjust`, { new_quantity: Number(target), reason })); if (r) onDone(); };
  return <Shell title="Sheet count correction" desc="Enter the sheets really in the rack. The difference is recorded with your reason; history is kept." onClose={onClose} a={a}><form onSubmit={submit} className="space-y-3">
    <p className="text-sm">System says: <strong>{fmtNum(item.quantity, 0)} sheets</strong></p>
    <Field label="Counted sheets"><Input required type="number" min="0" step="1" value={target} onChange={(e) => setTarget(e.target.value)} /></Field>
    {diff !== null && <p className="text-sm">{diff === 0 ? "No difference." : `Correction: ${diff > 0 ? "+" : ""}${diff} sheets`}</p>}
    <Field label="Reason (required)"><Input required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={target === "" || diff === 0 || reason.trim().length < 3}>Record correction</Button></div></form></Shell>;
}
