import { useState } from "react";
import { del, get, patch, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Textarea } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtDate } from "@/lib/utils";

const TONE: Record<string, "good" | "warn" | "bad" | "neutral"> = { operational: "good", idle: "neutral", maintenance: "warn", faulty: "bad" };
const STATUSES = ["operational", "idle", "maintenance", "faulty"];

/** Machines: add, edit, change status, report faults, log maintenance, see downtime history, retire. */
export default function Machines() {
  const { has } = useAuth();
  const canWrite = has("machines.write"); const canReport = has("machines.report");
  const l = useLoad(() => get<any[]>("/machines"), []);
  const depts = useLoad(() => get<any[]>("/departments").catch(() => []), []);
  const [dlg, setDlg] = useState<{ kind: "new" | "edit" | "status" | "fault" | "maint" | "history" | "retire"; m?: any } | null>(null);
  const dname = (id: number | null) => (depts.data || []).find((d) => d.id === id)?.name || "–";
  const rows = l.data || [];
  const down = rows.filter((m) => m.status === "faulty" || m.status === "maintenance");
  const done = () => { setDlg(null); l.reload(); };
  return <div className="space-y-4"><PageHeader title="Machines" sub="Status, faults and maintenance" help="admin-machines">{canWrite && <Button onClick={() => setDlg({ kind: "new" })}>Add machine</Button>}</PageHeader>
    <ErrorNotice error={l.error} />
    {down.length > 0 && <Notice kind="warning" title={`${down.length} machine(s) not available`}>{down.map((m) => `${m.name} (${m.status})`).join(", ")}</Notice>}
    {l.loading ? <Spinner /> : <DataTable csv="machines" rows={rows} empty="No machines yet." cols={[
      { key: "name", label: "Machine" }, { key: "category", label: "Type" },
      { key: "department_id", label: "Department", render: (r: any) => dname(r.department_id), value: (r: any) => dname(r.department_id) },
      { key: "status", label: "Status", render: (r: any) => <Badge tone={TONE[r.status] || "neutral"}>{r.status}</Badge> },
      { key: "a", label: "", render: (r: any) => <div className="flex flex-wrap gap-1"><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "history", m: r })}>History</Button>
        {canReport && <Button size="sm" variant="outline" onClick={() => setDlg({ kind: "fault", m: r })}>Report fault</Button>}
        {canWrite && <><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "status", m: r })}>Status</Button><Button size="sm" variant="outline" onClick={() => setDlg({ kind: "maint", m: r })}>Log maintenance</Button>
          <Button size="sm" variant="ghost" onClick={() => setDlg({ kind: "edit", m: r })}>Edit</Button><Button size="sm" variant="ghost" onClick={() => setDlg({ kind: "retire", m: r })}>Retire</Button></>}</div> }]} />}
    {(dlg?.kind === "new" || dlg?.kind === "edit") && <EditDlg m={dlg.m} depts={depts.data || []} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "status" && <StatusDlg m={dlg.m} onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "fault" && <TextDlg title={`Report a fault: ${dlg.m.name}`} label="What is wrong?" path={`/machines/${dlg.m.id}/report-fault`} field="reason" ok="Fault reported. The machine is marked faulty." cta="Report fault" onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "maint" && <TextDlg title={`Log maintenance: ${dlg.m.name}`} label="What was done?" path={`/machines/${dlg.m.id}/maintenance`} field="description" ok="Maintenance logged." cta="Save" onClose={() => setDlg(null)} onDone={done} />}
    {dlg?.kind === "history" && <HistoryDlg m={dlg.m} onClose={() => setDlg(null)} />}
    {dlg?.kind === "retire" && <RetireDlg m={dlg.m} onClose={() => setDlg(null)} onDone={done} />}</div>;
}

function Shell({ title, desc, a, onClose, children }: { title: string; desc?: string; a?: any; onClose: () => void; children: React.ReactNode }) {
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title={title} description={desc} className="w-[min(96vw,560px)]">{a?.error && <Notice kind="error">{a.error}</Notice>}{children}</DialogContent></Dialog>;
}

function EditDlg({ m, depts, onClose, onDone }: { m?: any; depts: any[]; onClose: () => void; onDone: () => void }) {
  const [name, setName] = useState(m?.name || ""); const [cat, setCat] = useState(m?.category || ""); const [dept, setDept] = useState(m?.department_id ? String(m.department_id) : ""); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault();
    const r = await a.run(() => (m ? patch(`/machines/${m.id}`, { name, category: cat, ...(dept ? { department_id: Number(dept) } : { clear_department: true }) }) : post("/machines", { name, category: cat, department_id: dept ? Number(dept) : null }))); if (r) onDone(); };
  return <Shell title={m ? `Edit ${m.name}` : "Add machine"} a={a} onClose={onClose}><form onSubmit={submit} className="space-y-3">
    <Field label="Name"><Input required value={name} onChange={(e) => setName(e.target.value)} /></Field><Field label="Type (laser, press brake…)"><Input value={cat} onChange={(e) => setCat(e.target.value)} /></Field>
    <Field label="Department"><Select value={dept} onChange={(e) => setDept(e.target.value)}><option value="">None</option>{depts.filter((d) => d.is_active || d.id === m?.department_id).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>{m ? "Save" : "Add"}</Button></div></form></Shell>;
}

function StatusDlg({ m, onClose, onDone }: { m: any; onClose: () => void; onDone: () => void }) {
  const [status, setStatus] = useState(m.status); const [reason, setReason] = useState(""); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/machines/${m.id}/status`, { status, reason })); if (r) onDone(); };
  return <Shell title={`Status: ${m.name}`} desc="Going to faulty or maintenance starts a downtime record; going back to operational ends it." a={a} onClose={onClose}><form onSubmit={submit} className="space-y-3">
    <Field label="New status"><Select value={status} onChange={(e) => setStatus(e.target.value)}>{STATUSES.map((s) => <option key={s}>{s}</option>)}</Select></Field>
    <Field label="Reason"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={status === m.status}>Change</Button></div></form></Shell>;
}

function TextDlg({ title, label, path, field, ok, cta, onClose, onDone }: { title: string; label: string; path: string; field: string; ok: string; cta: string; onClose: () => void; onDone: () => void }) {
  const [text, setText] = useState(""); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(path, { [field]: text }), ok); if (r) onDone(); };
  return <Shell title={title} a={a} onClose={onClose}><form onSubmit={submit} className="space-y-3"><Field label={label}><Textarea required minLength={3} value={text} onChange={(e) => setText(e.target.value)} /></Field>
    <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={text.trim().length < 3}>{cta}</Button></div></form></Shell>;
}

function HistoryDlg({ m, onClose }: { m: any; onClose: () => void }) {
  const h = useLoad(() => get<any>(`/machines/${m.id}/history`), [m.id]);
  return <Shell title={`${m.name}: history`} onClose={onClose}>{h.loading ? <Spinner /> : <div className="max-h-[60vh] space-y-4 overflow-auto text-sm">
    <div><p className="mb-1 font-medium">Downtime</p>{(h.data?.downtime || []).length === 0 ? <p className="text-xs text-muted-foreground">None recorded.</p> : <ul className="space-y-1 text-xs">{h.data.downtime.map((d: any, i: number) => <li key={i} className="rounded border p-1.5">{fmtDate(d.started_at, true)} → {d.ended_at ? fmtDate(d.ended_at, true) : <strong>still down</strong>} · {d.reason || "no reason given"}</li>)}</ul>}</div>
    <div><p className="mb-1 font-medium">Maintenance</p>{(h.data?.maintenance || []).length === 0 ? <p className="text-xs text-muted-foreground">None recorded.</p> : <ul className="space-y-1 text-xs">{h.data.maintenance.map((d: any, i: number) => <li key={i} className="rounded border p-1.5">{fmtDate(d.at, true)} · {d.description}</li>)}</ul>}</div></div>}</Shell>;
}

function RetireDlg({ m, onClose, onDone }: { m: any; onClose: () => void; onDone: () => void }) {
  const a = useAction();
  const go = async () => { const r = await a.run(() => del(`/machines/${m.id}`)); if (r !== undefined) onDone(); };
  return <Shell title={`Retire ${m.name}?`} desc="It disappears from the list. Its history is kept, and adding a machine with the same name brings it back." a={a} onClose={onClose}>
    <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Keep</Button><Button variant="destructive" onClick={go} loading={a.busy}>Retire</Button></div></Shell>;
}
