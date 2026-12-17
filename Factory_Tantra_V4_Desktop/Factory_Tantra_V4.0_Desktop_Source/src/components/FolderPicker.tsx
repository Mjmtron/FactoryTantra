import { useState } from "react";
import { ChevronRight, Folder } from "lucide-react";
import { get } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { Button, Dialog, DialogContent, Field, Input, Notice, Spinner } from "@/components/ui";
import { ErrorNotice } from "@/components/Page";

/** Pick one folder of the approved drawing library (Ref pdf -> company -> variant). Nothing is registered here; the caller decides what to do with the path. */
export function FolderPicker({ open, onClose, onPick, title = "Choose the drawing folder" }: { open: boolean; onClose: () => void; onPick: (path: string) => void; title?: string }) {
  const [path, setPath] = useState("");
  const [manual, setManual] = useState("");
  const view = useLoad(() => (open ? get<any>("/drawings/browse", { path }) : Promise.resolve(null)), [open, path]);
  const v = view.data;
  const crumbs = v && !v.is_root_list && v.path ? (v.path as string).split(/[\\/]+/).filter(Boolean).slice(-3).join(" / ") : "";
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={title} description="Open the company folder, then the variant folder that holds this order's PDFs." className="w-[min(96vw,720px)]">
        <ErrorNotice error={view.error?.status === 409 ? null : view.error} />
        {view.error?.status === 409 && <Notice kind="warning" title="Browsing is disabled">{view.error.message}</Notice>}
        {view.loading ? <Spinner /> : v && (
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm"><span className="font-mono text-xs break-all">{crumbs || "Approved roots"}</span>
              {v.parent !== null && !v.is_root_list && <Button size="sm" variant="outline" onClick={() => setPath(v.parent || "")}>Up</Button>}
              {!v.is_root_list && <Button size="sm" variant="ghost" onClick={() => setPath("")}>Roots</Button>}</div>
            <ul className="max-h-72 divide-y overflow-auto rounded border" aria-label="Folders">
              {v.entries.length === 0 && <li className="p-3 text-sm text-muted-foreground">No sub-folders here.</li>}
              {v.entries.map((e: any) => (
                <li key={e.path} className="flex items-center justify-between gap-2 p-2 text-sm">
                  <button className="flex flex-1 items-center gap-2 text-left hover:underline" onClick={() => setPath(e.path)}><Folder className="h-4 w-4" />{e.name}
                    {e.pdf_count ? <span className="text-xs text-muted-foreground">({e.pdf_count} PDF)</span> : null}<ChevronRight className="ml-auto h-4 w-4 text-muted-foreground" /></button>
                </li>))}
            </ul>
            {!v.is_root_list && <div className="flex items-center justify-between gap-2 rounded border bg-muted/40 p-2"><span className="text-xs text-muted-foreground">Use the folder you are looking at{v.pdf_count ? ` (${v.pdf_count} PDF)` : ""}</span>
              <Button onClick={() => onPick(v.path)}>Use this folder</Button></div>}
          </div>)}
        {view.error?.status === 409 && <div className="mt-3 flex items-end gap-2"><Field label="Folder path on the server"><Input value={manual} onChange={(e) => setManual(e.target.value)} placeholder="D:\Factory Tantra\Ref PDF\Company\Variant" /></Field><Button onClick={() => onPick(manual)} disabled={manual.trim().length < 2}>Use</Button></div>}
      </DialogContent>
    </Dialog>
  );
}
