import { useState } from "react";
import { del, get, patch, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Spinner } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";

/** v4.3 Job-title management: add, rename, choose which operations a title may do, deactivate / reactivate, and delete only
 *  when nobody (primary or additional title) depends on it. The server enforces every rule; history is never destroyed. */
export default function JobTitles() {
  const { has } = useAuth();
  const canEdit = has("jobtitles.write");
  const list = useLoad(() => get<any[]>("/job-titles"), []);
  const procs = useLoad(() => get<any[]>("/processes"), []);
  const [edit, setEdit] = useState<any | "new" | null>(null);
  const [del_, setDel] = useState<{ t: any; check: any } | null>(null);
  const a = useAction();

  const askDelete = async (t: any) => { const check = await a.run(() => get(`/job-titles/${t.id}/deletion-check`)); if (check) setDel({ t, check }); };
  const doDelete = async () => { if (!del_) return; const r = await a.run(async () => { await del(`/job-titles/${del_.t.id}`); return true; }, "Job title deleted."); if (r) { setDel(null); list.reload(); } };
  const toggle = async (t: any) => { const r = await a.run(() => patch(`/job-titles/${t.id}`, { is_active: !t.is_active }), t.is_active ? "Deactivated. People who hold it keep it; it cannot be given to anyone new." : "Reactivated."); if (r) list.reload(); };

  return (
    <div>
      <PageHeader title="Job titles" sub="What each title is allowed to work on">
        {canEdit && <Button onClick={() => setEdit("new")}>New job title</Button>}
      </PageHeader>
      <div className="space-y-3">
        <ErrorNotice error={list.error || a.error} />
        {a.ok && <Notice kind="success">{a.ok}</Notice>}
        {list.loading ? <Spinner /> : <DataTable csv="job-titles" rows={list.data || []} empty="No job titles yet."
          cols={[{ key: "name", label: "Job title" },
            { key: "is_active", label: "Status", render: (t: any) => <Badge tone={t.is_active ? "good" : "warn"}>{t.is_active ? "Active" : "Inactive"}</Badge> },
            { key: "processes", label: "Operations", render: (t: any) => (t.processes || []).join(", ") || "None" },
            { key: "employees", label: "People", num: true },
            { key: "actions", label: "", render: (t: any) => canEdit && (
              <div className="flex flex-wrap gap-1">
                <Button size="sm" variant="outline" onClick={() => setEdit(t)}>Edit</Button>
                <Button size="sm" variant="outline" onClick={() => toggle(t)}>{t.is_active ? "Deactivate" : "Reactivate"}</Button>
                <Button size="sm" variant="destructive" onClick={() => askDelete(t)}>Delete…</Button>
              </div>) }]} />}
      </div>
      {edit && <TitleDialog title={edit === "new" ? null : edit} procs={procs.data || []} onClose={() => setEdit(null)} onDone={() => { setEdit(null); list.reload(); }} />}
      <Dialog open={!!del_} onOpenChange={(o) => !o && setDel(null)}>
        <DialogContent title={del_ ? `Delete: ${del_.t.name}` : ""} description="Check what depends on this title">
          {del_ && <div className="space-y-3 text-sm">
            {del_.check.can_delete ? <Notice kind="warning" title="Permanent deletion">{del_.check.reason} This cannot be undone.</Notice>
              : <Notice kind="error" title="Deletion is blocked">{del_.check.reason} {del_.check.alternative}</Notice>}
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setDel(null)}>Cancel</Button>
              {del_.check.can_delete ? <Button variant="destructive" onClick={doDelete} loading={a.busy}>Delete</Button> : <Button onClick={async () => { const t = del_.t; setDel(null); await toggle(t); }}>Deactivate instead</Button>}</div>
          </div>}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function TitleDialog({ title, procs, onClose, onDone }: { title: any | null; procs: any[]; onClose: () => void; onDone: () => void }) {
  const [name, setName] = useState(title?.name ?? "");
  const [ids, setIds] = useState<number[]>(title?.process_ids ?? []);
  const a = useAction();
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await a.run(() => (title ? patch(`/job-titles/${title.id}`, { name, process_ids: ids }) : post("/job-titles", { name, process_ids: ids })));
    if (r) onDone();
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={title ? `Edit ${title.name}` : "New job title"} description="Choose the operations people with this title may work on">
        <form onSubmit={submit} className="space-y-3">
          {a.error && <Notice kind="error">{a.error}</Notice>}
          <Field label="Name"><Input required value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Operations"><div className="flex flex-wrap gap-3">{procs.map((p) => (
            <label key={p.id} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={ids.includes(p.id)} onChange={(e) => setIds(e.target.checked ? [...ids, p.id] : ids.filter((x) => x !== p.id))} />{p.name}</label>))}</div></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Save</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
