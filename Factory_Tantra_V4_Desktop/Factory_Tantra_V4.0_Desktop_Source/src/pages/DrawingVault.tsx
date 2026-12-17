import { useState } from "react";
import { ChevronRight, Folder, FolderCheck, RefreshCw } from "lucide-react";
import { del, get, patch, post, blobUrl } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Tabs } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtDate } from "@/lib/utils";

export default function DrawingVault() {
  const [tab, setTab] = useState("library");
  const status = useLoad(() => get<any>("/drawings/library/status"), []);
  const folders = useLoad(() => get<any[]>("/drawings/folders"), []);
  const a = useAction();
  const [browse, setBrowse] = useState(false);
  const scan = async () => { const r = await a.run(() => post("/drawings/scan", {}), "Scan finished."); if (r) { status.reload(); folders.reload(); } };
  const s = status.data;
  const last = s?.last_scan;
  return (
    <div className="space-y-4">
      <PageHeader title="Drawing Vault" sub="Reference PDFs from the factory computer's drawing library" help="admin-drawing-vault" tutorial="first-drawing-folder">
        <Button variant="outline" onClick={() => setBrowse(true)}><Folder className="h-4 w-4" />Browse Drawing Library</Button>
        <Button onClick={scan} loading={a.busy}><RefreshCw className="h-4 w-4" />Scan now</Button>
      </PageHeader>
      <TutorialBanner id="first-drawing-folder" />
      <ErrorNotice error={a.error || status.error} />
      {a.ok && <Notice kind="success">{a.ok}</Notice>}
      {s && !s.approved_roots_configured && <Notice kind="warning" title="Folder browsing is not enabled">
        This server has no approved drawing folders (DRAWING_ALLOWED_ROOTS is empty). {s.config && <>It looked for its settings in <code className="break-all">{s.config.env_file}</code> ({s.config.env_file_found ? "file found" : <strong>file NOT found</strong>}). </>}
        If you just edited <code>.env</code>: restart the server, and make sure you edited the <code>.env</code> shown above, not a copy in another folder. You can still register a folder by typing its path.</Notice>}
      {s?.config?.roots?.filter((r: any) => r.exists === false || r.exists === null).map((r: any) => <Notice key={r.path} kind="warning" title="An approved folder is not reachable from the server">
        <code className="break-all">{r.path}</code> {r.exists === null ? "did not answer in time (network share offline?)." : "does not exist on the server computer. The path must exist on the PC that runs the server."}</Notice>)}
      {s && <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6" data-testid="scan-status">
        {[["Last scan", s.last_scan_at ? fmtDate(s.last_scan_at, true) : "never"], ["PDFs indexed", s.total_indexed], ["New", last?.new ?? "–"], ["Modified", last?.modified ?? "–"], ["Missing", s.missing_files], ["Duplicates", s.duplicate_files]].map(([k, v]) => (
          <Card key={String(k)}><CardContent className="p-3"><p className="text-xs text-muted-foreground">{k}</p><p className="text-lg font-semibold tabular-nums">{String(v)}</p></CardContent></Card>))}
        <Card><CardContent className="p-3"><p className="text-xs text-muted-foreground">Unmatched drawings</p><p className="text-lg font-semibold tabular-nums">{s.unmatched_drawings}</p></CardContent></Card>
        <Card><CardContent className="p-3"><p className="text-xs text-muted-foreground">Moved / renamed</p><p className="text-lg font-semibold tabular-nums">{last?.moved ?? "–"}</p></CardContent></Card>
        <Card><CardContent className="p-3"><p className="text-xs text-muted-foreground">Scan errors</p><p className={"text-lg font-semibold tabular-nums " + (s.folder_errors.length ? "text-destructive" : "")}>{s.folder_errors.length}</p></CardContent></Card>
      </div>}
      {s?.folder_errors?.length > 0 && <Notice kind="error" title="Scan errors">{s.folder_errors.map((e: any) => e.message).join(" · ")}</Notice>}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "library", label: "Registered folders" }, { id: "unmatched", label: "Unmatched drawings" }, { id: "aliases", label: "Aliases" }]} />
      {tab === "library" && <Folders rows={folders.data || []} loading={folders.loading} reload={() => { folders.reload(); status.reload(); }} />}
      {tab === "unmatched" && <Unmatched />}
      {tab === "aliases" && <Aliases />}
      <BrowseDialog open={browse} onClose={() => setBrowse(false)} onRegistered={() => { setBrowse(false); folders.reload(); status.reload(); }} />
    </div>
  );
}

function Folders({ rows, loading, reload }: { rows: any[]; loading: boolean; reload: () => void }) {
  const a = useAction();
  const [checks, setChecks] = useState<Record<number, any>>({});   // (hooks must stay above the early return)
  if (loading) return <Spinner />;
  const verify = async (id: number) => { const r: any = await a.run(() => post(`/drawings/folders/${id}/verify`, {}), "Folder checked."); if (r?.access) setChecks((c) => ({ ...c, [id]: r.access })); reload(); };
  const reactivate = async (id: number) => { const r = await a.run(() => patch(`/drawings/folders/${id}`, { is_active: true }), "Folder is active again."); if (r) { await post("/drawings/scan", {}).catch(() => {}); reload(); } };
  const remove = async (id: number) => { if (window.confirm("Stop watching this folder? Indexed drawings and approved links are kept.")) { await a.run(() => del(`/drawings/folders/${id}`)); reload(); } };
  return <div className="space-y-2"><ErrorNotice error={a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
    <DataTable rows={rows} empty="No folder is registered yet. Use Browse Drawing Library to pick your reference-PDF root folder."
      cols={[{ key: "label", label: "Label" }, { key: "path", label: "Folder" }, { key: "order_id", label: "Order", render: (r) => (r.order_id ? `#${r.order_id}` : <Badge tone="info">library</Badge>) },
        { key: "verify_state", label: "State", render: (r) => <div>{!r.is_active ? <Badge tone="bad">removed</Badge> : <Badge tone={r.verify_state === "ok" ? "good" : "warn"}>{r.verify_state || "unknown"}</Badge>}<span className="ml-2 text-xs text-muted-foreground">{r.files} PDF(s) indexed</span>{checks[r.id] && <p className="mt-1 max-w-xs text-xs text-muted-foreground" data-testid="folder-check">{checks[r.id].pdf_count} PDF(s) found{checks[r.id].message ? `. ${checks[r.id].message}` : "."}</p>}</div> }, { key: "last_scan_at", label: "Last scan", render: (r) => fmtDate(r.last_scan_at, true) },
        { key: "act", label: "", render: (r) => <div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => verify(r.id)}>Check</Button>{r.is_active ? <Button size="sm" variant="ghost" onClick={() => remove(r.id)}>Remove</Button> : <Button size="sm" onClick={() => reactivate(r.id)}>Re-activate</Button>}</div> }]} /></div>;
}

function BrowseDialog({ open, onClose, onRegistered }: { open: boolean; onClose: () => void; onRegistered: () => void }) {
  const [path, setPath] = useState("");
  const [manual, setManual] = useState("");
  const [label, setLabel] = useState("Reference drawings");
  const view = useLoad(() => (open ? get<any>("/drawings/browse", { path }) : Promise.resolve(null)), [open, path]);
  const a = useAction();
  const register = async (p: string) => { const r = await a.run(() => post("/drawings/folders", { path: p, label })); if (r) { await post("/drawings/scan", {}); onRegistered(); } };
  const v = view.data;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="Browse Drawing Library" description="Only folders inside the approved drawing roots are shown." className="w-[min(96vw,720px)]">
        <ErrorNotice error={view.error?.status === 409 ? null : view.error} />
        {view.error?.status === 409 && <Notice kind="warning" title="Browsing is disabled">{view.error.message}</Notice>}
        {a.error && <Notice kind="error">{a.error}</Notice>}
        {view.loading ? <Spinner /> : v && (
          <div className="space-y-3">
            <div className="flex items-center gap-2 text-sm"><span className="font-mono text-xs break-all">{v.path || "Approved roots"}</span>{v.parent !== null && !v.is_root_list && <Button size="sm" variant="outline" onClick={() => setPath(v.parent || "")}>Up</Button>}{!v.is_root_list && <Button size="sm" variant="ghost" onClick={() => setPath("")}>Roots</Button>}</div>
            <ul className="max-h-72 divide-y overflow-auto rounded border" aria-label="Folders">
              {v.entries.length === 0 && <li className="p-3 text-sm text-muted-foreground">No sub-folders here.</li>}
              {v.entries.map((e: any) => (
                <li key={e.path} className="flex items-center justify-between gap-2 p-2 text-sm">
                  <button className="flex flex-1 items-center gap-2 text-left hover:underline" onClick={() => setPath(e.path)}>{e.registered ? <FolderCheck className="h-4 w-4 text-success" /> : <Folder className="h-4 w-4" />}{e.name}
                    {e.pdf_count ? <span className="text-xs text-muted-foreground">({e.pdf_count} PDF)</span> : null}<ChevronRight className="ml-auto h-4 w-4 text-muted-foreground" /></button>
                </li>))}
            </ul>
            {!v.is_root_list && <div className="flex items-end gap-2"><Field label="Label"><Input value={label} onChange={(e) => setLabel(e.target.value)} /></Field>
              <Button onClick={() => register(v.path)} loading={a.busy} disabled={v.registered}>{v.registered ? "Already registered" : "Register this folder & scan"}</Button></div>}
          </div>)}
        {view.error?.status === 409 && <div className="mt-3 flex items-end gap-2"><Field label="Folder path on the server"><Input value={manual} onChange={(e) => setManual(e.target.value)} placeholder="D:\Factory Tantra\Ref PDF" /></Field><Button onClick={() => register(manual)} loading={a.busy}>Register</Button></div>}
      </DialogContent>
    </Dialog>
  );
}

function Unmatched() {
  const rows = useLoad(() => get<any[]>("/drawings/library/unmatched", { limit: 200 }), []);
  const [pdf, setPdf] = useState<string | null>(null);
  const a = useAction();
  const show = async (id: number) => { const u = await a.run(() => blobUrl(`/drawings/${id}/file`)); if (u) setPdf(u); };
  if (rows.loading) return <Spinner />;
  return <div className="space-y-2"><ErrorNotice error={rows.error || a.error} />
    <DataTable csv="unmatched-drawings" rows={rows.data || []} empty="Every indexed drawing is linked to a part."
      cols={[{ key: "filename", label: "File" }, { key: "company", label: "Company" }, { key: "product", label: "Product" }, { key: "variant", label: "Variant" }, { key: "drawing_number", label: "Drawing no." }, { key: "revision", label: "Rev" }, { key: "folder", label: "Folder" },
        { key: "p", label: "", render: (r) => <Button size="sm" variant="outline" onClick={() => show(r.id)}>Preview</Button> }]} />
    <Dialog open={!!pdf} onOpenChange={(o) => { if (!o && pdf) { URL.revokeObjectURL(pdf); setPdf(null); } }}><DialogContent title="Drawing preview" className="w-[min(96vw,1000px)]">{pdf && <iframe title="PDF" src={pdf} className="h-[75vh] w-full rounded border" />}</DialogContent></Dialog></div>;
}

function Aliases() {
  const [kind, setKind] = useState("company");
  const list = useLoad(() => get<any[]>("/drawings/aliases", { kind }), [kind]);
  const names = useLoad(() => get<any[]>("/drawings/library/names", { kind }), [kind]);
  const a = useAction();
  const [alias, setAlias] = useState(""); const [canon, setCanon] = useState("");
  const add = async (e?: React.FormEvent) => { e?.preventDefault(); const r = await a.run(() => post("/drawings/aliases", { kind, alias, canonical: canon }), "Alias saved. It affects future matching only."); if (r) { setAlias(""); setCanon(""); list.reload(); names.reload(); } };
  const remove = async (id: number) => { await a.run(() => del(`/drawings/aliases/${id}`)); list.reload(); names.reload(); };
  const edit = async (r: any) => { const c = window.prompt("Canonical name", r.canonical); if (c && c !== r.canonical) { await a.run(() => patch(`/drawings/aliases/${r.id}`, { canonical: c })); list.reload(); } };
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2"><Select aria-label="Alias kind" value={kind} onChange={(e) => setKind(e.target.value)}><option value="company">Company</option><option value="product">Product</option><option value="variant">Variant</option></Select>
        <p className="text-xs text-muted-foreground">Teach the system that different spellings mean the same {kind}.</p></div>
      <ErrorNotice error={a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <form onSubmit={add} className="flex flex-wrap items-end gap-2"><Field label="Folder / alias name"><Input required value={alias} onChange={(e) => setAlias(e.target.value)} placeholder="ABC Ind." /></Field>
        <Field label="Means (canonical name)"><Input required value={canon} onChange={(e) => setCanon(e.target.value)} placeholder="ABC Industries" /></Field><Button type="submit" loading={a.busy}>Add alias</Button></form>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card><CardHeader><CardTitle>Aliases</CardTitle></CardHeader><CardContent><DataTable rows={list.data || []} empty="No aliases yet." cols={[{ key: "alias", label: "Alias" }, { key: "canonical", label: "Means" },
          { key: "x", label: "", render: (r) => <div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => edit(r)}>Edit</Button><Button size="sm" variant="ghost" onClick={() => remove(r.id)}>Remove</Button></div> }]} /></CardContent></Card>
        <Card><CardHeader><CardTitle>Folder names found in the library</CardTitle></CardHeader><CardContent><DataTable rows={names.data || []} empty="No library folders scanned yet." cols={[{ key: "name", label: "Name" }, { key: "files", label: "PDFs", num: true },
          { key: "mapped", label: "Mapped", render: (r) => <Badge tone={r.mapped ? "good" : "warn"}>{r.mapped ? "yes" : "no"}</Badge> }]} /></CardContent></Card>
      </div>
    </div>
  );
}
