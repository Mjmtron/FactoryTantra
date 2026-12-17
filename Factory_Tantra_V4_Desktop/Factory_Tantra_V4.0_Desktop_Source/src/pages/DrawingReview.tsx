import { useState } from "react";
import { blobUrl, post } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { Badge, Button, Dialog, DialogContent, Notice } from "@/components/ui";

/** Administrator decision for a part whose drawing match is uncertain: shows every candidate with company / product / variant,
 *  folder, revision and a PDF preview. Nothing is linked until the administrator presses Link. */
export function ReviewDialog({ data, onClose, onLinked }: { data: { part: any; d: any } | null; onClose: () => void; onLinked: () => void }) {
  const act = useAction();
  const [pdf, setPdf] = useState<string | null>(null);
  const show = async (id: number) => { const u = await act.run(() => blobUrl(`/drawings/${id}/file`)); if (u) { if (pdf) URL.revokeObjectURL(pdf); setPdf(u); } };
  const link = async (fileId: number) => { const r = await act.run(() => post("/drawings/links", { component_id: data!.part.id, drawing_file_id: fileId, reason: "Chosen by administrator in desktop review" })); if (r) onLinked(); };
  return (
    <Dialog open={!!data} onOpenChange={(o) => { if (!o) { if (pdf) URL.revokeObjectURL(pdf); setPdf(null); onClose(); } }}>
      <DialogContent title={`Choose drawing: ${data?.part.name ?? ""}`} description={data?.d.message} className="w-[min(96vw,1100px)]">
        {act.error && <Notice kind="error">{act.error}</Notice>}
        <div className="grid gap-3 lg:grid-cols-2">
          <ul className="space-y-2" aria-label="Candidate drawings">
            {(data?.d.candidates || []).map((c: any) => (
              <li key={c.drawing_file_id} className="rounded border p-3 text-sm">
                <div className="flex items-center justify-between"><strong>{c.filename}</strong><Badge tone={c.unique_exact ? "good" : c.company_mismatch ? "bad" : "warn"}>score {c.score}</Badge></div>
                <dl className="mt-1 grid grid-cols-2 gap-x-3 text-xs text-muted-foreground">
                  <dt>Company</dt><dd>{c.company || "–"}</dd><dt>Product</dt><dd>{c.product || "–"}</dd><dt>Variant</dt><dd>{c.variant || "–"}</dd>
                  <dt>Drawing no.</dt><dd>{c.drawing_number || "–"}</dd><dt>Revision</dt><dd>{c.revision || "–"}</dd><dt>Folder</dt><dd className="break-all">{c.folder || "–"}</dd>
                </dl>
                {c.signals?.length > 0 && <p className="mt-1 text-xs">{c.signals.join(" · ")}</p>}
                <div className="mt-2 flex gap-2"><Button size="sm" variant="outline" onClick={() => show(c.drawing_file_id)}>Preview</Button><Button size="sm" onClick={() => link(c.drawing_file_id)} loading={act.busy}>Link this drawing</Button></div>
              </li>))}
          </ul>
          <div>{pdf ? <iframe title="Candidate PDF" src={pdf} className="h-[60vh] w-full rounded border" /> : <p className="rounded border p-6 text-center text-sm text-muted-foreground">Choose Preview to compare a candidate.</p>}</div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
