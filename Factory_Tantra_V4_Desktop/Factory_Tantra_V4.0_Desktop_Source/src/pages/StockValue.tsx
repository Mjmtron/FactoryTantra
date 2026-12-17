import { useState } from "react";
import { get, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Spinner } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtMoney, fmtNum } from "@/lib/utils";

/** Owner / finance only. Stock value = quantity on hand x the item's current unit price. Items with no price are listed as "no price" and are never counted as zero. */
export default function StockValue() {
  const [archived, setArchived] = useState(false);
  const l = useLoad(() => get<any>("/inventory/valuation", { include_archived: archived }), [archived]);
  const [edit, setEdit] = useState<any | null>(null);
  const [price, setPrice] = useState("");
  const [note, setNote] = useState("");
  const a = useAction();
  const d = l.data;
  const open = (r: any) => { setEdit(r); setPrice(r.unit_price == null ? "" : String(Number(r.unit_price))); setNote(""); a.clear(); };
  const save = async () => {
    const v = price.trim() === "" ? null : Number(price);
    const r = await a.run(() => put(`/inventory/${edit.item_id}/price`, { unit_price: v, note: note.trim() }), v == null ? "Price cleared" : "Price saved");
    if (r) { setEdit(null); l.reload(); }
  };
  const bad = price.trim() !== "" && (!Number.isFinite(Number(price)) || Number(price) < 0);
  return <div className="space-y-4">
    <PageHeader title="Stock Value" sub="What the stock on hand is worth: quantity × current unit price" help="owner-profitability" />
    <ErrorNotice error={l.error} />
    {a.ok && !edit && <Notice kind="success">{a.ok}</Notice>}
    <Notice kind="info">Value is <strong>quantity on hand × the price you enter</strong> (reserved stock is still yours; removed items are left out). Items without a price show “no price” and are <strong>not</strong> counted as zero. Price changes are recorded with who and when.</Notice>
    {l.loading ? <Spinner /> : d && <>
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Total stock value (priced items)</p><p className="text-2xl font-semibold">{fmtMoney(d.total_value)}</p></div>
        <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Items</p><p className="text-2xl font-semibold">{fmtNum(d.items)}</p></div>
        <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Without a price</p><p className="text-2xl font-semibold">{fmtNum(d.unpriced_items)}</p></div>
      </div>
      <DataTable csv="stock-value-by-category" rows={d.categories} empty="No stock yet." cols={[
        { key: "category", label: "Category" }, { key: "items", label: "Items" }, { key: "unpriced_items", label: "No price" },
        { key: "value", label: "Value", render: (r: any) => fmtMoney(r.value) }]} />
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Include removed items</label>
      <DataTable csv="stock-value" rows={d.rows} empty="No stock items." onRow={open} cols={[
        { key: "name", label: "Item" }, { key: "category", label: "Category" }, { key: "material", label: "Material", render: (r: any) => r.material || "–" },
        { key: "quantity", label: "On hand", render: (r: any) => `${fmtNum(r.quantity)} ${r.unit}` },
        { key: "unit_price", label: "Unit price", value: (r: any) => r.unit_price ?? "", render: (r: any) => r.unit_price == null ? <Badge tone="warn" title="Not entered. This is not the same as zero.">no price</Badge> : fmtMoney(r.unit_price) },
        { key: "value", label: "Value", value: (r: any) => r.value ?? "", render: (r: any) => r.value == null ? "–" : fmtMoney(r.value) }]} />
      <p className="text-xs text-muted-foreground">Click an item to set or change its price.</p>
    </>}
    <Dialog open={!!edit} onOpenChange={(o) => { if (!o) setEdit(null); }}>
      <DialogContent title="Unit price" description={edit ? `${edit.name} · per ${edit.unit}` : ""} className="w-[min(96vw,460px)]">
        <ErrorNotice error={a.error} />
        <div className="space-y-3">
          <Field label={`Price per ${edit?.unit || "unit"} (leave empty for no price)`}><Input inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} /></Field>
          <Field label="Note (optional)"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Supplier quote, November" /></Field>
          {bad && <Notice kind="warning">Enter a number of zero or more.</Notice>}
          <div className="flex justify-end"><Button onClick={save} loading={a.busy} disabled={bad}>Save price</Button></div>
        </div>
      </DialogContent>
    </Dialog>
  </div>;
}
