import { useState } from "react";
import { get, post, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtDate, fmtMoney } from "@/lib/utils";

const KINDS: Record<string, string> = { material: "Material", labour: "Labour", machine: "Machine", electricity: "Electricity", outsourced: "Outsourcing", transportation: "Transportation", rework: "Rework", other: "Other expenses" };
const money = (v: any) => (v == null ? <span className="text-muted-foreground" title="Not entered. This is not the same as zero.">not entered</span> : fmtMoney(v));

/** Owner only. Enter the customer price and costs for each order and see contribution, margin and variance. Nothing is estimated for you: a figure exists only if somebody entered it. */
export default function Profitability() {
  const l = useLoad(() => get<any>("/owner/finance/profitability"), []);
  const [open, setOpen] = useState<number | null>(null);
  const [help, setHelp] = useState(false);
  const d = l.data; const rows: any[] = d?.orders || [];
  return <div className="space-y-4"><PageHeader title="Profitability" sub="Price, cost and profit by order. Click an order to enter or correct its figures." help="owner-profitability"><Button variant="outline" onClick={() => setHelp(!help)}>{help ? "Hide" : "What do these words mean?"}</Button></PageHeader>
    <ErrorNotice error={l.error} />
    {help && <Notice kind="info" title="Plain-language guide"><ul className="list-disc space-y-1 pl-5 text-sm">
      <li><strong>Customer price</strong>: what the customer pays for the order (revenue).</li>
      <li><strong>Estimated cost</strong>: what you expected the work to cost. <strong>Actual cost</strong>: what it really cost. They are kept apart.</li>
      <li><strong>Contribution</strong> = customer price − actual cost. <strong>Margin</strong> = contribution ÷ customer price.</li>
      <li><strong>Variance</strong> = actual − estimate. Positive means it cost more than expected. It is shown only for cost types that have both numbers.</li>
      <li><strong>“Not entered”</strong> means nobody has recorded that figure yet. The system never treats it as ₹0, and never guesses.</li>
      <li>Entries are never overwritten. A wrong entry is voided with a reason and stays visible in the history.</li></ul></Notice>}
    {l.loading ? <Spinner /> : <>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[["Orders", d?.orders_total], ["With price and actual cost", d?.orders_with_complete_data], ["Price entered (total)", fmtMoney(d?.total_price_where_known)], ["Contribution (complete orders only)", d?.total_contribution_actual == null ? "–" : fmtMoney(d.total_contribution_actual)]].map(([k, v]) => <div key={String(k)} className="rounded-md border p-3"><p className="text-xs text-muted-foreground">{k}</p><p className="text-xl font-semibold">{v ?? 0}</p></div>)}</div>
      <DataTable csv="profitability" rows={rows} empty="No orders yet." onRow={(r) => setOpen(r.order_id)} cols={[
        { key: "order_number", label: "Order" }, { key: "status", label: "Status" },
        { key: "customer_price", label: "Price", num: true, render: (r: any) => money(r.customer_price) },
        { key: "estimated_cost", label: "Estimated cost", num: true, render: (r: any) => money(r.estimated_cost) },
        { key: "actual_cost", label: "Actual cost", num: true, render: (r: any) => money(r.actual_cost) },
        { key: "variance_total", label: "Variance", num: true, render: (r: any) => (r.variance_total == null ? <span className="text-muted-foreground">–</span> : <span className={r.variance_total > 0 ? "text-destructive" : "text-success"}>{r.variance_total > 0 ? "+" : ""}{fmtMoney(r.variance_total)}</span>) },
        { key: "contribution_actual", label: "Contribution", num: true, render: (r: any) => money(r.contribution_actual) },
        { key: "margin_pct_actual", label: "Margin", num: true, render: (r: any) => (r.margin_pct_actual == null ? "–" : `${r.margin_pct_actual}%`) },
        { key: "complete", label: "Data", render: (r: any) => (r.complete ? <Badge tone="good">complete</Badge> : <Badge tone="warn" >{r.missing[0] || "incomplete"}</Badge>), value: (r: any) => (r.complete ? "complete" : r.missing.join("; ")) },
        { key: "e", label: "", render: (r: any) => <Button size="sm" variant="outline" onClick={() => setOpen(r.order_id)}>Edit figures</Button> }]} /></>}
    {open != null && <OrderPanel id={open} onClose={() => setOpen(null)} onChanged={() => l.reload()} />}</div>;
}

function OrderPanel({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const d = useLoad(() => get<any>(`/owner/finance/orders/${id}`), [id]);
  const [price, setPrice] = useState<string | null>(null); const [pnote, setPnote] = useState<string | null>(null);
  const [c, setC] = useState({ kind: "material", basis: "actual", amount: "", incurred_on: "", note: "" });
  const [voiding, setVoiding] = useState<number | null>(null); const [reason, setReason] = useState("");
  const a = useAction();
  const o = d.data;
  const refresh = () => { d.reload(); onChanged(); };
  if (!o) return <Dialog open onOpenChange={(x) => !x && onClose()}><DialogContent title="Order finance"><ErrorNotice error={d.error} />{d.loading && <Spinner />}</DialogContent></Dialog>;
  const savePrice = async () => { const r = await a.run(() => put(`/owner/finance/orders/${id}/price`, { customer_price: price === "" ? null : Number(price ?? o.customer_price), note: pnote ?? "" }), "Price saved."); if (r) { setPrice(null); setPnote(null); refresh(); } };
  const addCost = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/owner/finance/orders/${id}/costs`, { kind: c.kind, basis: c.basis, amount: Number(c.amount), incurred_on: c.incurred_on || undefined, note: c.note }), "Cost entry added."); if (r) { setC({ ...c, amount: "", note: "" }); refresh(); } };
  const voidIt = async () => { const r = await a.run(() => post(`/owner/finance/costs/${voiding}/void`, { reason }), "Entry voided. It stays in the history."); if (r) { setVoiding(null); setReason(""); refresh(); } };
  const kinds = Object.keys(KINDS);
  return <Dialog open onOpenChange={(x) => { if (!x) { a.clear(); onClose(); } }}><DialogContent title={`Order ${o.order_number}: finance`} description="Everything you enter here is saved immediately and recorded in the audit log." className="w-[min(96vw,900px)]">
    <div className="max-h-[75vh] space-y-5 overflow-auto pr-1 text-sm">{a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      {o.missing.length > 0 && <Notice kind="warning" title="Figures still missing">{o.missing.join(" · ")}. Profit is only shown where the needed figures have been entered.</Notice>}
      <section className="grid gap-3 sm:grid-cols-4">{[["Customer price", money(o.customer_price)], ["Estimated cost", money(o.estimated_cost)], ["Actual cost", money(o.actual_cost)], ["Contribution", money(o.contribution_actual)]].map(([k, v]) => <div key={String(k)} className="rounded border p-2"><p className="text-xs text-muted-foreground">{k}</p><p className="text-lg font-semibold">{v}</p></div>)}
        <div className="rounded border p-2"><p className="text-xs text-muted-foreground">Margin</p><p className="text-lg font-semibold">{o.margin_pct_actual == null ? "–" : `${o.margin_pct_actual}%`}</p></div>
        <div className="rounded border p-2"><p className="text-xs text-muted-foreground">Variance (actual − estimate)</p><p className="text-lg font-semibold">{o.variance_total == null ? "–" : fmtMoney(o.variance_total)}</p></div>
        <div className="rounded border p-2 sm:col-span-2"><p className="text-xs text-muted-foreground">If the estimates were also spent</p><p className="text-lg font-semibold">{o.contribution_if_estimates_used == null ? "–" : fmtMoney(o.contribution_if_estimates_used)}</p></div></section>
      <section className="space-y-2"><p className="font-medium">Customer price</p><div className="flex flex-wrap items-end gap-2"><Field label="Price (₹)"><Input type="number" min="0" step="0.01" className="w-44" value={price ?? (o.customer_price ?? "")} onChange={(e) => setPrice(e.target.value)} /></Field>
        <Field label="Note (PO number…)"><Input className="w-56" value={pnote ?? ""} onChange={(e) => setPnote(e.target.value)} /></Field><Button size="sm" onClick={savePrice} loading={a.busy} disabled={price === null && pnote === null}>Save price</Button></div></section>
      <section className="space-y-1"><p className="font-medium">Cost by type</p><table className="w-full text-left text-xs"><thead className="text-muted-foreground"><tr><th className="py-1">Type</th><th className="text-right">Estimated</th><th className="text-right">Actual</th><th className="text-right">Variance</th></tr></thead>
        <tbody>{kinds.map((k) => { const e = o.estimated_by_kind[k], ac = o.actual_by_kind[k]; const v = o.variance_by_kind[k]; return <tr key={k} className="border-t"><td className="py-1">{KINDS[k]}</td><td className="text-right">{money(e)}</td><td className="text-right">{money(ac)}</td><td className="text-right">{v == null ? "–" : (v > 0 ? "+" : "") + fmtMoney(v)}</td></tr>; })}</tbody></table>
        <p className="text-xs text-muted-foreground">{o.variance_note}</p></section>
      <section className="space-y-2"><p className="font-medium">Add a cost</p><form onSubmit={addCost} className="flex flex-wrap items-end gap-2">
        <Field label="Type"><Select value={c.kind} onChange={(e) => setC({ ...c, kind: e.target.value })} className="w-44">{kinds.map((k) => <option key={k} value={k}>{KINDS[k]}</option>)}</Select></Field>
        <Field label="Estimate or actual"><Select value={c.basis} onChange={(e) => setC({ ...c, basis: e.target.value })} className="w-40"><option value="actual">Actual (spent)</option><option value="estimate">Estimate (expected)</option></Select></Field>
        <Field label="Amount (₹)"><Input required type="number" min="0" step="0.01" className="w-36" value={c.amount} onChange={(e) => setC({ ...c, amount: e.target.value })} /></Field>
        <Field label="Date"><Input type="date" className="w-40" value={c.incurred_on} onChange={(e) => setC({ ...c, incurred_on: e.target.value })} /></Field>
        <Field label="Note"><Input className="w-48" value={c.note} onChange={(e) => setC({ ...c, note: e.target.value })} /></Field><Button type="submit" size="sm" loading={a.busy} disabled={!c.amount}>Add</Button></form></section>
      <section className="space-y-1"><p className="font-medium">Entries</p>{o.entries.length === 0 ? <p className="text-xs text-muted-foreground">No cost entries yet.</p> : <ul className="space-y-1 text-xs">{o.entries.map((e: any) => <li key={e.id} className={"flex flex-wrap items-center gap-2 rounded border p-1.5 " + (e.voided ? "opacity-60 line-through" : "")}>
        <Badge tone={e.basis === "actual" ? "info" : "neutral"}>{e.basis}</Badge><span>{KINDS[e.kind] || e.kind}</span><strong>{fmtMoney(e.amount)}</strong><span className="text-muted-foreground">{fmtDate(e.incurred_on)} {e.note}</span>
        {e.voided ? <span className="no-underline">voided: {e.void_reason}</span> : voiding === e.id ? <span className="ml-auto flex items-center gap-1"><Input className="h-7 w-44" placeholder="Reason (required)" value={reason} onChange={(x) => setReason(x.target.value)} /><Button size="sm" variant="destructive" disabled={reason.trim().length < 3} onClick={voidIt}>Void</Button><Button size="sm" variant="outline" onClick={() => setVoiding(null)}>Keep</Button></span> : <Button size="sm" variant="ghost" className="ml-auto" onClick={() => { setVoiding(e.id); setReason(""); }}>Void</Button>}</li>)}</ul>}</section>
    </div></DialogContent></Dialog>;
}
