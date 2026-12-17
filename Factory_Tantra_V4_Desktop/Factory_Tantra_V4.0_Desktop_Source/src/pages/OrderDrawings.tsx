import { useState } from "react";
import { FolderOpen, RefreshCw } from "lucide-react";
import { del, get, post, put, blobUrl } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Notice, Spinner } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice } from "@/components/Page";
import { FolderPicker } from "@/components/FolderPicker";

const LABEL: Record<string, string> = { linked: "Linked", exact: "Exact match", probable: "Likely match", choose: "Choose", not_found: "Not in folder", no_folder: "No folder", no_name: "No PDF name", link_problem: "Needs attention" };
const TONE: Record<string, string> = { linked: "good", exact: "good", probable: "info", choose: "warn", not_found: "danger", no_folder: "neutral", no_name: "neutral", link_problem: "danger" };

/** The order's drawing list (Excel "PDF Name") against the PDFs of its folder: who has a drawing, who needs a decision, what is missing. */
export function OrderDrawings({ orderId, onChanged }: { orderId: number | string; onChanged?: () => void }) {
  const m = useLoad(() => get<any>(`/drawings/orders/${orderId}/manifest`), [orderId]);
  const [pick, setPick] = useState(false);
  const [pdf, setPdf] = useState<string | null>(null);
  const [showExtra, setShowExtra] = useState(false);
  const act = useAction();
  const [warn, setWarn] = useState<string[]>([]);
  const done = () => { m.reload(); onChanged?.(); };
  const choose = async (path: string) => {
    setPick(false);
    const r = await act.run(() => put<any>(`/drawings/orders/${orderId}/folder`, { path }), "Folder chosen and checked");
    setWarn(r?.warnings || []);
    done();
  };
  const match = async (probable: boolean) => { await act.run(() => post(`/drawings/orders/${orderId}/match`, { include_probable: probable, rescan: true }), probable ? "Linked exact and likely matches" : "Re-checked the folder"); done(); };
  const link = async (cid: number, fid: number) => { await act.run(() => post("/drawings/links", { component_id: cid, drawing_file_id: fid }), "Drawing linked"); done(); };
  const detach = async (folder_id: number, subpath: string) => { await act.run(() => del(`/drawings/orders/${orderId}/folder?folder_id=${folder_id}&subpath=${encodeURIComponent(subpath)}`), "Folder removed from this order (linked drawings stay)"); done(); };
  const view = async (fid: number) => { const u = await act.run(() => blobUrl(`/drawings/${fid}/file`)); if (u) setPdf(u); };
  const d = m.data, s = d?.summary;
  return (
    <Card><CardHeader><CardTitle>Drawings (PDF)</CardTitle></CardHeader><CardContent className="space-y-3">
      <ErrorNotice error={m.error || act.error} />
      {act.ok && <Notice kind="success">{act.ok}</Notice>}
      {warn.map((w, i) => <Notice key={i} kind="warning">{w}</Notice>)}
      {m.loading ? <Spinner /> : d && <>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => setPick(true)}><FolderOpen className="mr-1 h-4 w-4" />{d.has_folder ? "Add another folder" : "Choose drawing folder"}</Button>
          {d.has_folder && <Button size="sm" variant="outline" onClick={() => match(false)} loading={act.busy}><RefreshCw className="mr-1 h-4 w-4" />Check folder again</Button>}
          {s.probable > 0 && <Button size="sm" variant="outline" onClick={() => match(true)} loading={act.busy}>Link likely matches too</Button>}
        </div>
        {d.folders.map((f: any) => <div key={`${f.folder_id}/${f.subpath}`} className="flex items-center justify-between gap-2 rounded border p-2 text-xs"><span className="break-all font-mono">{f.path || f.label}</span>
          <Button size="sm" variant="ghost" onClick={() => detach(f.folder_id, f.subpath)}>Remove</Button></div>)}
        {!d.has_folder && <Notice kind="info">Choose the folder (Ref pdf → company → variant) that holds this order's PDFs. Parts whose PDF name matches a file exactly get their drawing automatically; anything unclear stays for you to decide.</Notice>}
        {d.warnings.map((w: string, i: number) => <Notice key={i} kind="warning">{w}</Notice>)}
        {d.has_folder && <p className="text-sm text-muted-foreground">{s.linked} of {s.parts} parts have a drawing · {s.pdfs_in_folder} PDF{s.pdfs_in_folder === 1 ? "" : "s"} in the folder
          {s.not_found ? ` · ${s.not_found} not in the folder` : ""}{s.choose ? ` · ${s.choose} need a choice` : ""}{s.probable ? ` · ${s.probable} likely` : ""}{s.unlisted_pdfs ? ` · ${s.unlisted_pdfs} PDF(s) not in the Excel list` : ""}</p>}
        <DataTable csv={`order-${d.order_number}-drawings`} rows={d.rows} empty="This order has no parts yet."
          cols={[{ key: "suborder", label: "Sub-order" }, { key: "part", label: "Part" }, { key: "looked_for", label: "PDF name asked for", render: (r: any) => r.looked_for || "–" },
            { key: "state", label: "Drawing", value: (r: any) => r.state, render: (r: any) => <Badge tone={(TONE[r.state] || "neutral") as any} title={r.message}>{LABEL[r.state] || r.state}</Badge> },
            { key: "file", label: "PDF", value: (r: any) => r.linked?.filename || r.candidates?.[0]?.filename || "", render: (r: any) => r.linked
              ? <span className="flex items-center gap-2">{r.linked.filename}{r.differs_from_excel && <Badge tone="warn" title="The Excel list now names a different PDF">differs from Excel</Badge>}
                <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); view(r.linked.drawing_file_id); }}>View</Button></span>
              : r.candidates?.length ? <span className="flex flex-col gap-1">{r.candidates.slice(0, 4).map((c: any) => <span key={c.drawing_file_id} className="flex items-center gap-2 text-xs">
                  <span title={c.reason}>{c.filename}</span><Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); view(c.drawing_file_id); }}>View</Button>
                  <Button size="sm" onClick={(e) => { e.stopPropagation(); link(r.component_id, c.drawing_file_id); }}>Use this</Button></span>)}</span> : "–" }]} />
        {d.unlisted_files.length > 0 && <div><Button size="sm" variant="ghost" onClick={() => setShowExtra(!showExtra)}>{showExtra ? "Hide" : "Show"} {d.unlisted_files.length} PDF(s) in the folder that no part asks for</Button>
          {showExtra && <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">{d.unlisted_files.map((u: any) => <li key={u.drawing_file_id}>{u.rel_path}</li>)}</ul>}</div>}
      </>}
      <FolderPicker open={pick} onClose={() => setPick(false)} onPick={choose} />
      <Dialog open={!!pdf} onOpenChange={(o) => { if (!o && pdf) { URL.revokeObjectURL(pdf); setPdf(null); } }}>
        <DialogContent title="Drawing preview" className="w-[min(96vw,1000px)]">{pdf && <iframe title="Drawing PDF" src={pdf} className="h-[75vh] w-full rounded border" />}</DialogContent>
      </Dialog>
    </CardContent></Card>
  );
}
