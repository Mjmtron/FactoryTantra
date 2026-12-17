import { useState } from "react";
import { ApiError, del, get, patch, post, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Textarea } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";

/** Department management: create / describe / activate, which production stages it handles (its workflow), who is in it, safe removal. */
export default function Departments() {
  const { has } = useAuth();
  const canEdit = has("employees.write");
  const list = useLoad(() => get<any[]>("/departments"), []);
  const [open, setOpen] = useState<number | "new" | null>(null);
  const rows = list.data || [];
  return <div className="space-y-4">
    <PageHeader title="Departments" sub="Who works where, and which production stages each department handles" help="admin-departments" />
    <ErrorNotice error={list.error} />
    {canEdit && <div className="flex justify-end"><Button onClick={() => setOpen("new")}>New department</Button></div>}
    {list.loading && !list.data ? <Spinner /> : rows.length === 0 ? <Notice kind="info" title="No departments yet">Create one, choose the stages it handles, then add its employees.</Notice> :
      <div className="overflow-x-auto rounded-md border"><table className="w-full text-sm" aria-label="Departments"><thead className="bg-muted/50 text-left text-xs uppercase tracking-wide text-muted-foreground"><tr>{["Department", "Handles", "People", "Open work", "Status", ""].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
        <tbody>{rows.map((d) => <tr key={d.id} className="border-t align-top">
          <td className="px-3 py-2"><p className="font-medium">{d.name}</p>{d.description && <p className="max-w-sm text-xs text-muted-foreground">{d.description}</p>}</td>
          <td className="px-3 py-2"><div className="flex flex-wrap gap-1">{d.processes.length ? d.processes.map((p: any) => <Badge key={p.id} tone="neutral">{p.name}</Badge>) : <span className="text-xs text-muted-foreground">No stages chosen</span>}</div></td>
          <td className="px-3 py-2 tabular-nums">{d.member_count}</td><td className="px-3 py-2 tabular-nums">{d.active_tasks}</td>
          <td className="px-3 py-2"><Badge tone={d.is_active ? "good" : "warn"}>{d.is_active ? "Active" : "Inactive"}</Badge></td>
          <td className="px-3 py-2 text-right"><Button size="sm" variant="outline" onClick={() => setOpen(d.id)}>{canEdit ? "Manage" : "View"}</Button></td></tr>)}</tbody></table></div>}
    <p className="text-xs text-muted-foreground">Work for a production stage goes to the department that handles it: every active member can see it, join it and continue it.</p>
    {open === "new" && <NewDialog onClose={() => setOpen(null)} onDone={() => { setOpen(null); list.reload(); }} />}
    {typeof open === "number" && <ManageDialog id={open} canEdit={canEdit} all={rows} onClose={() => setOpen(null)} onChanged={() => list.reload()} />}
  </div>;
}

function NewDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const procs = useLoad(() => get<any[]>("/processes"), []);
  const [name, setName] = useState(""); const [desc, setDesc] = useState(""); const [sel, setSel] = useState<number[]>([]);
  const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post("/departments", { name, description: desc, process_ids: sel })); if (r) onDone(); };
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title="New department" description="It appears everywhere departments are chosen, as soon as it is saved.">
    <form onSubmit={submit} className="space-y-3">{a.error && <Notice kind="error">{a.error}</Notice>}
      <Field label="Name"><Input required value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label="Description (optional)"><Textarea maxLength={500} value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
      <StagePicker procs={procs.data || []} sel={sel} onChange={setSel} />
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Create</Button></div></form></DialogContent></Dialog>;
}

function StagePicker({ procs, sel, onChange }: { procs: any[]; sel: number[]; onChange: (v: number[]) => void }) {
  return <fieldset className="space-y-1"><legend className="text-sm font-medium">Production stages this department handles</legend>
    <div className="grid grid-cols-2 gap-1 text-sm">{procs.map((p) => <label key={p.id} className="flex items-center gap-2"><input type="checkbox" checked={sel.includes(p.id)} onChange={(e) => onChange(e.target.checked ? [...sel, p.id] : sel.filter((x) => x !== p.id))} />{p.name}</label>)}</div></fieldset>;
}

function ManageDialog({ id, canEdit, all, onClose, onChanged }: { id: number; canEdit: boolean; all: any[]; onClose: () => void; onChanged: () => void }) {
  const d = useLoad(() => get<any>(`/departments/${id}`), [id]);
  const procs = useLoad(() => get<any[]>("/processes"), []);
  const users = useLoad(() => (canEdit ? get<any[]>("/users", { status: "active" }) : Promise.resolve([])), [canEdit]);
  const [name, setName] = useState<string | null>(null); const [desc, setDesc] = useState<string | null>(null);
  const [stages, setStages] = useState<number[] | null>(null);
  const [add, setAdd] = useState(""); const [target, setTarget] = useState(""); const [blockers, setBlockers] = useState<any | null>(null);
  const a = useAction();
  const dep = d.data;
  const refresh = () => { d.reload(); onChanged(); };
  if (!dep) return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title="Department"><ErrorNotice error={d.error} />{d.loading && <Spinner />}</DialogContent></Dialog>;
  const curStages = stages ?? dep.processes.map((p: any) => p.id);
  const saveBasics = async () => { const r = await a.run(() => patch(`/departments/${id}`, { name: name ?? dep.name, description: desc ?? dep.description }), "Saved."); if (r) { setName(null); setDesc(null); refresh(); } };
  const saveStages = async () => { const r = await a.run(() => put(`/departments/${id}/processes`, { process_ids: curStages }), "Stages saved."); if (r) { setStages(null); refresh(); } };
  const toggle = async () => { const r: any = await a.run(() => patch(`/departments/${id}`, { is_active: !dep.is_active }), dep.is_active ? "Department deactivated." : "Department activated."); if (r) { refresh(); } };
  const addMember = async () => { if (!add) return; const r = await a.run(() => put(`/departments/${id}/members`, { user_ids: [Number(add)] }), "Employee moved into this department."); if (r) { setAdd(""); refresh(); users.reload(); } };
  const removeMember = async (uid: number) => { const r = await a.run(() => del(`/departments/${id}/members/${uid}`), "Employee removed from this department."); if (r) { refresh(); users.reload(); } };
  const remove = async (reassign?: string, detach?: boolean) => {
    try { await del(`/departments/${id}${reassign ? `?reassign_to=${reassign}` : detach ? "?detach=true" : ""}`); onChanged(); onClose(); }
    catch (e) { const det = e instanceof ApiError ? e.data?.detail : null; if (e instanceof ApiError && e.status === 409 && (det?.code === "department_has_active_work" || det?.code === "department_has_employees")) setBlockers(det); else a.run(() => Promise.reject(e)); }
  };
  const others = all.filter((x) => x.id !== id && x.is_active);
  const candidates = (users.data || []).filter((u) => u.department_id !== id);   // v4.3: the owner may belong to a department too
  return <Dialog open onOpenChange={(o) => { if (!o) { a.clear(); onClose(); } }}><DialogContent title={dep.name} description="Manage this department" className="w-[min(96vw,760px)]">
    <div className="max-h-[75vh] space-y-5 overflow-auto pr-1 text-sm">{a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <section className="space-y-2"><div className="grid gap-2 sm:grid-cols-2"><Field label="Name"><Input disabled={!canEdit} value={name ?? dep.name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Status"><div className="flex items-center gap-2"><Badge tone={dep.is_active ? "good" : "warn"}>{dep.is_active ? "Active" : "Inactive"}</Badge>{canEdit && <Button size="sm" variant="outline" onClick={toggle}>{dep.is_active ? "Deactivate" : "Activate"}</Button>}</div></Field></div>
        <Field label="Description"><Textarea disabled={!canEdit} maxLength={500} value={desc ?? dep.description} onChange={(e) => setDesc(e.target.value)} /></Field>
        {canEdit && (name !== null || desc !== null) && <Button size="sm" onClick={saveBasics} loading={a.busy}>Save details</Button>}</section>
      <section className="space-y-2"><StagePicker procs={procs.data || []} sel={curStages} onChange={canEdit ? setStages : () => {}} />
        <p className="text-xs text-muted-foreground">Members of this department can see, join and continue tasks of these stages. {dep.active_tasks} open task(s) on these stages right now.</p>
        {canEdit && stages !== null && <Button size="sm" onClick={saveStages} loading={a.busy}>Save stages</Button>}</section>
      <section className="space-y-2"><p className="font-medium">People ({dep.members.length})</p>
        {dep.members.length === 0 ? <p className="text-xs text-muted-foreground">Nobody yet.</p> : <ul className="divide-y rounded border">{dep.members.map((m: any) => <li key={m.user_id} className="flex items-center justify-between px-2 py-1.5"><span>{m.name}{m.job_title && <span className="ml-2 text-xs text-muted-foreground">{m.job_title}</span>}{!m.is_active && <Badge tone="warn" className="ml-2">inactive</Badge>}</span>{canEdit && <Button size="sm" variant="ghost" onClick={() => removeMember(m.user_id)}>Remove</Button>}</li>)}</ul>}
        {canEdit && <div className="flex items-end gap-2"><Field label="Add an employee (moves them from their current department)"><Select value={add} onChange={(e) => setAdd(e.target.value)} className="w-72"><option value="">Choose…</option>{candidates.map((u) => <option key={u.id} value={u.id}>{u.full_name}{u.department ? ` (now: ${u.department})` : ""}</option>)}</Select></Field><Button size="sm" onClick={addMember} disabled={!add} loading={a.busy}>Add</Button></div>}
        <p className="text-xs text-muted-foreground">Moving someone never changes the history or XP they already earned.</p></section>
      {canEdit && <section className="space-y-2 border-t pt-3"><p className="font-medium text-destructive">Delete department</p>
        {blockers ? <Notice kind="warning" title={blockers.code === "department_has_employees" ? "People still belong to this department" : "This department still carries open work"}>{blockers.message}
          <div className="mt-2 flex items-end gap-2"><Field label="Hand over to"><Select value={target} onChange={(e) => setTarget(e.target.value)} className="w-56"><option value="">Choose…</option>{others.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select></Field>
            <Button size="sm" variant="destructive" disabled={!target} onClick={() => remove(target)}>Move everything and delete</Button>
            {blockers.code === "department_has_employees" && <Button size="sm" variant="outline" onClick={() => remove(undefined, true)}>Delete and leave them without a department</Button>}</div></Notice>
          : <div className="flex items-center gap-2"><Button size="sm" variant="outline" onClick={() => remove()}>Delete…</Button><span className="text-xs text-muted-foreground">You will be asked where people and open work should go. History is never deleted.</span></div>}</section>}
    </div></DialogContent></Dialog>;
}
