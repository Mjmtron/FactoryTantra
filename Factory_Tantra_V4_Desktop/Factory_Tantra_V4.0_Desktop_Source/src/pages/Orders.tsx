import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { get, post, del, blobUrl } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Card, CardContent, CardHeader, CardTitle } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtDate, fmtNum } from "@/lib/utils";
import { ReviewDialog } from "./DrawingReview";
import { OrderDrawings } from "./OrderDrawings";
import { FolderPicker } from "@/components/FolderPicker";

const tone = (s: string) => (s === "completed" ? "good" : s === "open" ? "info" : "neutral");

export default function Orders() {
  const { has } = useAuth();
  const nav = useNavigate();
  const [showArchived, setShowArchived] = useState(false);
  const { data, error, loading, reload } = useLoad(() => get<any[]>("/orders", { archived: showArchived }), [showArchived]);
  const [open, setOpen] = useState(false);
  return (
    <div>
      <PageHeader title="Orders" sub="All customer orders and their progress" help="admin-orders" tutorial="first-order">
        <label className="flex items-center gap-1 text-xs text-muted-foreground"><input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />Archived</label>
        {has("orders.write") && <Button onClick={() => setOpen(true)}>New order</Button>}
      </PageHeader>
      <TutorialBanner id="first-order" />
      <ErrorNotice error={error} />
      {loading ? <Spinner /> : (
        <DataTable csv="orders" rows={data || []} onRow={(r) => nav(`/orders/${r.id}`)} empty="No orders yet. Create one or import an Excel file."
          cols={[{ key: "order_number", label: "Order" }, { key: "company", label: "Company" }, { key: "expected_delivery", label: "Due", render: (r) => fmtDate(r.expected_delivery) },
            { key: "status", label: "Status", render: (r) => <Badge tone={tone(r.status) as any}>{r.status}</Badge> },
            { key: "priority", label: "Priority", num: true },
            { key: "progress_pct", label: "Progress", num: true, render: (r) => <ProgressBar v={r.progress_pct} /> }, { key: "components", label: "Parts", num: true }]} />)}
      <NewOrder open={open} onClose={() => setOpen(false)} onDone={() => { setOpen(false); reload(); }} />
    </div>
  );
}

export const ProgressBar = ({ v }: { v: number }) => (
  <div className="flex items-center gap-2" aria-label={`${fmtNum(v, 0)} percent`}><div className="h-2 w-24 overflow-hidden rounded bg-muted"><div className="h-full bg-primary" style={{ width: `${Math.min(100, v || 0)}%` }} /></div><span className="text-xs tabular-nums">{fmtNum(v, 0)}%</span></div>
);

function NewOrder({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const companies = useLoad(() => get<any[]>("/companies"), []);
  const { busy, error, run } = useAction();
  const [f, setF] = useState({ company_id: "", order_number: "", expected_delivery: "", priority: "4", description: "", drawing_folder: "" });
  const [pick, setPick] = useState(false);
  const [late, setLate] = useState("");   // the order was created but its drawing folder could not be attached
  const { has } = useAuth();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await run(() => post("/orders", { company_id: Number(f.company_id), order_number: f.order_number.trim(), expected_delivery: f.expected_delivery || null, priority: Number(f.priority), description: f.description, drawing_folder: f.drawing_folder }));
    if (!r) return;
    if (r.drawing_folder && !r.drawing_folder.attached) setLate(`Order created, but its drawing folder was not attached: ${r.drawing_folder.error}. Open the order and choose the folder again.`);
    else onDone();
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="New order" description="Create an empty order, then add products and parts, or use Excel Import to build it from a spreadsheet.">
        <form onSubmit={submit} className="space-y-3">
          {error && <Notice kind="error">{error}</Notice>}
          <Field label="Company"><Select required value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })} className="w-full"><option value="">Choose…</option>{(companies.data || []).filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
          <Field label="Order number"><Input required value={f.order_number} onChange={(e) => setF({ ...f, order_number: e.target.value })} /></Field>
          <div className="grid grid-cols-2 gap-3"><Field label="Expected delivery"><Input type="date" value={f.expected_delivery} onChange={(e) => setF({ ...f, expected_delivery: e.target.value })} /></Field>
            <Field label="Priority"><Select value={f.priority} onChange={(e) => setF({ ...f, priority: e.target.value })} className="w-full">{[[1, "1 - Urgent"], [2, "2 - High"], [3, "3 - Normal"], [4, "4 - Low (default)"]].map(([n, l]) => <option key={n} value={n}>{l}</option>)}</Select></Field></div>
          <Field label="Description"><Input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
          {has("drawings.manage") && <Field label="Drawing folder (optional - can be chosen later)"><div className="flex items-center gap-2"><Input readOnly value={f.drawing_folder} placeholder="Not chosen" onClick={() => setPick(true)} />
            <Button type="button" variant="outline" onClick={() => setPick(true)}>Browse</Button>{f.drawing_folder && <Button type="button" variant="ghost" onClick={() => setF({ ...f, drawing_folder: "" })}>Clear</Button>}</div></Field>}
          {late && <Notice kind="warning">{late} <Button type="button" size="sm" onClick={onDone}>OK</Button></Notice>}
          <FolderPicker open={pick} onClose={() => setPick(false)} onPick={(p) => { setF({ ...f, drawing_folder: p }); setPick(false); }} />
          <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={busy}>Create order</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function OrderDetail() {
  const { id } = useParams();
  const { has } = useAuth();
  const order = useLoad(() => get<any>(`/orders/${id}`), [id]);
  const draw = useLoad(() => (has("drawings.manage") ? get<any>(`/drawings/orders/${id}/availability`) : Promise.resolve(null)), [id]);
  const [pdf, setPdf] = useState<string | null>(null);
  const [review, setReview] = useState<any | null>(null);   // all hooks stay above the early returns (rules of hooks)
  const act = useAction();
  if (order.loading) return <Spinner />;
  const o = order.data;
  if (!o) return <ErrorNotice error={order.error} />;
  const dmap: Record<number, any> = {};
  (draw.data?.parts || []).forEach((c: any) => { dmap[c.component_id] = c; });
  const linkUnique = async () => { await act.run(() => post(`/drawings/orders/${id}/link-unique`), "Linked all certain matches"); draw.reload(); };
  const preview = async (cid: number) => { const u = await act.run(() => blobUrl(`/drawings/components/${cid}/file`)); if (u) setPdf(u); };
  return (
    <div className="space-y-4">
      <PageHeader title={`Order ${o.order_number}`} sub={`${o.company} · due ${fmtDate(o.expected_delivery)}`} help="admin-orders">{has("orders.write") && o.status !== "removed" && <Button variant="outline" onClick={async () => { if (!window.confirm("Move this order to the bin?")) return; try { await del(`/orders/${o.id}`); window.location.assign("/desktop/orders"); } catch (e: any) { window.alert(e.message); } }}>Move to bin</Button>}<Button asChild variant="outline"><Link to="/orders">Back</Link></Button></PageHeader>
      <div className="grid gap-3 sm:grid-cols-4">
        <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Status</p><Badge tone={tone(o.status) as any}>{o.status}</Badge></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Progress</p><ProgressBar v={o.progress_pct} /></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Pieces</p><p className="text-lg font-semibold">{fmtNum(o.completed)} / {fmtNum(o.required)}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Bending parts</p><p className="text-lg font-semibold">{fmtNum(o.bending_parts)}</p></CardContent></Card>
      </div>
      <ErrorNotice error={act.error} />
      {act.ok && <Notice kind="success">{act.ok}</Notice>}
      {draw.data?.warnings?.length > 0 && <Notice kind="warning" title={`Drawings: ${draw.data.problems} of ${draw.data.total} parts need attention`}>{draw.data.warnings.slice(0, 4).join(" · ")}{" "}
        {draw.data.parts.some((x: any) => x.state === "unique_match_available") && <Button size="sm" onClick={linkUnique} loading={act.busy}>Link all certain matches</Button>}</Notice>}
      {has("drawings.manage") && <OrderDrawings orderId={id!} onChanged={draw.reload} />}
      <Card><CardHeader><CardTitle>Parts</CardTitle></CardHeader><CardContent>
        <DataTable csv={`order-${o.order_number}`} rows={o.parts || []} empty="This order has no parts yet."
          cols={[{ key: "name", label: "Part" }, { key: "drawing_number", label: "Drawing no." }, { key: "material", label: "Material" }, { key: "thickness_mm", label: "mm", num: true },
            { key: "required_qty", label: "Required", num: true }, { key: "completed_qty", label: "Done", num: true }, { key: "rejected_qty", label: "Rejected", num: true },
            { key: "needs_bending", label: "Bending", render: (r) => (r.needs_bending ? <Badge tone="info">bending</Badge> : "–"), value: (r) => (r.needs_bending ? "bending" : "") },
            ...(has("drawings.manage") ? [{ key: "drawing", label: "Drawing", value: (r: any) => dmap[r.id]?.state ?? "", render: (r: any) => {
              const d = dmap[r.id]; return <span className="flex items-center gap-2"><Badge tone={d?.state === "ok" ? "good" : d ? "warn" : "neutral"} title={d?.message}>{d?.state ?? "–"}</Badge>
                {d?.state === "ok" && <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); preview(r.id); }}>View PDF</Button>}
                {d?.candidates?.length > 0 && <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); setReview({ part: r, d }); }}>Review</Button>}</span>; } }] : [])]} />
      </CardContent></Card>
      <ReviewDialog data={review} onClose={() => setReview(null)} onLinked={() => { setReview(null); draw.reload(); }} />
      <Dialog open={!!pdf} onOpenChange={(o) => { if (!o && pdf) { URL.revokeObjectURL(pdf); setPdf(null); } }}>
        <DialogContent title="Drawing preview" className="w-[min(96vw,1000px)]">{pdf && <iframe title="Drawing PDF" src={pdf} className="h-[75vh] w-full rounded border" />}</DialogContent>
      </Dialog>
    </div>
  );
}
