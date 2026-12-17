import { useState } from "react";
import { get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Tabs, Textarea } from "@/components/ui";
import { AutoTable } from "@/components/AutoTable";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtDate } from "@/lib/utils";

const SEV: Record<string, "bad" | "warn" | "neutral"> = { high: "bad", medium: "warn", low: "neutral" };
const ST: Record<string, "good" | "warn" | "bad" | "neutral"> = { pending: "warn", approved: "good", rejected: "bad", open: "warn", reviewed: "good", dismissed: "neutral" };

/** Quality Control: anomalies the system detected, corrections to recorded work, rework. Every decision keeps its note and history. */
export default function Quality() {
  const { has } = useAuth();
  const canAct = has("production.correct");
  const [tab, setTab] = useState("anomalies");
  return <div className="space-y-3"><PageHeader title="Quality Control" sub="Anomalies, rework and corrections" help="admin-quality" />
    <Tabs value={tab} onChange={setTab} tabs={[{ id: "anomalies", label: "Anomalies" }, { id: "rework", label: "Rework" }, { id: "corrections", label: "Corrections" }]} />
    {tab === "anomalies" && <Anomalies canAct={canAct} />}{tab === "rework" && <Rework />}{tab === "corrections" && <Corrections canAct={canAct} />}</div>;
}

function Anomalies({ canAct }: { canAct: boolean }) {
  const [status, setStatus] = useState("open");
  const l = useLoad(() => get<any[]>("/anomalies", { status }), [status]);
  const [dlg, setDlg] = useState<{ a: any; to: "reviewed" | "dismissed" } | null>(null);
  const rows = l.data || [];
  return <div className="space-y-3"><div className="flex items-end gap-3"><Field label="Show"><Select aria-label="Anomaly status" value={status} onChange={(e) => setStatus(e.target.value)} className="w-40"><option value="open">Open</option><option value="reviewed">Reviewed</option><option value="dismissed">Dismissed</option></Select></Field>
    <p className="pb-2 text-xs text-muted-foreground">Anomalies are raised automatically from unusual production entries. Reviewing one records who looked at it and why.</p></div>
    <ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : rows.length === 0 ? <p className="py-6 text-center text-sm text-muted-foreground">No {status} anomalies.</p> :
      <ul className="space-y-2">{rows.map((a) => <li key={a.id} className="flex flex-wrap items-start gap-3 rounded-md border p-3 text-sm">
        <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><Badge tone={SEV[a.severity] || "neutral"}>{a.severity}</Badge><strong>{String(a.kind).replace(/_/g, " ")}</strong><Badge tone={ST[a.status] || "neutral"}>{a.status}</Badge><span className="ml-auto text-xs text-muted-foreground">{fmtDate(a.created_at, true)}</span></div>
          <p className="mt-1">{a.message}</p>{a.review_note && <p className="mt-1 text-xs text-muted-foreground">Review note: {a.review_note}</p>}</div>
        {canAct && a.status === "open" && <div className="flex gap-1"><Button size="sm" variant="outline" onClick={() => setDlg({ a, to: "reviewed" })}>Mark reviewed</Button><Button size="sm" variant="ghost" onClick={() => setDlg({ a, to: "dismissed" })}>Dismiss</Button></div>}</li>)}</ul>}
    {dlg && <NoteDialog title={dlg.to === "reviewed" ? "Mark as reviewed" : "Dismiss this anomaly"} cta={dlg.to === "reviewed" ? "Mark reviewed" : "Dismiss"} required={dlg.to === "dismissed"} path={`/anomalies/${dlg.a.id}/review`} body={(note) => ({ status: dlg.to, note })} onClose={() => setDlg(null)} onDone={() => { setDlg(null); l.reload(); }} />}</div>;
}

function Rework() {
  const l = useLoad(() => get<any[]>("/rework"), []);
  return <div className="space-y-3"><p className="text-xs text-muted-foreground">Pieces sent back for rework by inspection or by the stage that found the fault. They stay here until reworked and re-inspected.</p><ErrorNotice error={l.error} />
    {l.loading ? <Spinner /> : (l.data || []).length ? <AutoTable rows={l.data!} csv="rework" /> : <p className="py-6 text-center text-sm text-muted-foreground">Nothing is waiting for rework.</p>}</div>;
}

function Corrections({ canAct }: { canAct: boolean }) {
  const [status, setStatus] = useState("pending");
  const l = useLoad(() => get<any[]>("/corrections", { status: status || undefined }), [status]);
  const classes = useLoad(() => get<any[]>("/corrections/error-classes").catch(() => []), []);
  const [dlg, setDlg] = useState<{ c: any; approve: boolean } | null>(null);
  const [newOpen, setNewOpen] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const rows = l.data || [];
  const cls = (code: string) => (classes.data || []).find((x) => x.code === code)?.label || code;
  return <div className="space-y-3"><div className="flex flex-wrap items-end gap-3"><Field label="Show"><Select aria-label="Correction status" value={status} onChange={(e) => setStatus(e.target.value)} className="w-40"><option value="pending">Waiting for a decision</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="">All</option></Select></Field>
    <Button variant="outline" onClick={() => setNewOpen(true)}>Request a correction</Button>
    <p className="pb-2 text-xs text-muted-foreground">A correction fixes a wrongly recorded update. The original entry is never edited: approval adds a reversal and adjusts XP and material, with the decision note on record.</p></div>
    <ErrorNotice error={l.error} />{flash && <Notice kind="success">{flash}</Notice>}
    {l.loading ? <Spinner /> : rows.length === 0 ? <p className="py-6 text-center text-sm text-muted-foreground">No corrections here.</p> :
      <ul className="space-y-2">{rows.map((c) => <li key={c.id} className="flex flex-wrap items-start gap-3 rounded-md border p-3 text-sm">
        <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><strong>Update #{c.production_log_id}</strong><Badge tone={ST[c.status] || "neutral"}>{c.status}</Badge><Badge tone="neutral">{cls(c.error_class)}</Badge><span className="ml-auto text-xs text-muted-foreground">{fmtDate(c.created_at, true)}</span></div>
          <p className="mt-1">Recorded {c.original_completed} done / {c.original_rejected} rejected, should be <strong>{c.corrected_completed} done / {c.corrected_rejected} rejected</strong>.</p>
          <p className="text-muted-foreground">Reason: {c.reason}</p>
          {c.decided_at && <p className="mt-1 text-xs text-muted-foreground">Decided {fmtDate(c.decided_at, true)}{c.decision_note ? `: ${c.decision_note}` : ""}{c.xp_delta ? ` · XP change ${c.xp_delta > 0 ? "+" : ""}${c.xp_delta}` : ""}{c.material_adjustment_needed ? " · material adjustment needed" : ""}</p>}</div>
        {canAct && c.status === "pending" && <div className="flex gap-1"><Button size="sm" onClick={() => setDlg({ c, approve: true })}>Approve</Button><Button size="sm" variant="outline" onClick={() => setDlg({ c, approve: false })}>Reject</Button></div>}</li>)}</ul>}
    {dlg && <NoteDialog title={dlg.approve ? "Approve this correction" : "Reject this correction"} cta={dlg.approve ? "Approve" : "Reject"} required={!dlg.approve} path={`/corrections/${dlg.c.id}/decision`} body={(note) => ({ approve: dlg.approve, note })} onClose={() => setDlg(null)} onDone={() => { setDlg(null); l.reload(); }} />}
    {newOpen && <NewCorrection classes={classes.data || []} onClose={() => setNewOpen(false)} onDone={(r: any) => { setNewOpen(false); setStatus(""); setFlash(r?.status === "approved" ? "Correction recorded and approved straight away (managers do not need a second approval). The reversal and any XP or material change are in the history." : "Correction sent. It waits for a manager's decision."); l.reload(); }} />}</div>;
}

function NoteDialog({ title, cta, required, path, body, onClose, onDone }: { title: string; cta: string; required: boolean; path: string; body: (note: string) => any; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState(""); const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(path, body(note.trim()))); if (r) onDone(); };
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title={title} className="w-[min(96vw,520px)]">{a.error && <Notice kind="error">{a.error}</Notice>}
    <form onSubmit={submit} className="space-y-3"><Field label={required ? "Note (required)" : "Note (optional)"}><Textarea required={required} minLength={required ? 3 : 0} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={required && note.trim().length < 3}>{cta}</Button></div></form></DialogContent></Dialog>;
}

function NewCorrection({ classes, onClose, onDone }: { classes: any[]; onClose: () => void; onDone: (r: any) => void }) {
  const [task, setTask] = useState(""); const [logId, setLogId] = useState(""); const [done, setDone] = useState(""); const [rej, setRej] = useState(""); const [cls, setCls] = useState(""); const [reason, setReason] = useState("");
  const logs = useLoad(() => (task && Number(task) > 0 ? get<any[]>(`/tasks/${Number(task)}/logs`).catch(() => []) : Promise.resolve([])), [task]);
  const a = useAction();
  const entries = (logs.data || []).filter((l) => l.completed || l.rejected);
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post("/corrections", { production_log_id: Number(logId), corrected_completed: Number(done), corrected_rejected: Number(rej), reason, error_class: cls })); if (r) onDone(r); };
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent title="Request a correction" description="Pick the task, the wrongly recorded update, and what it should have been." className="w-[min(96vw,620px)]">{a.error && <Notice kind="error">{a.error}</Notice>}
    <form onSubmit={submit} className="space-y-3">
      <Field label="Task number"><Input type="number" min="1" value={task} onChange={(e) => { setTask(e.target.value); setLogId(""); }} placeholder="shown on the task" /></Field>
      <Field label="Which update?"><Select required value={logId} onChange={(e) => { setLogId(e.target.value); const l = entries.find((x) => String(x.id) === e.target.value); if (l) { setDone(String(l.completed)); setRej(String(l.rejected)); } }}><option value="">{task ? (logs.loading ? "Loading…" : entries.length ? "Choose…" : "No updates found") : "Enter the task number first"}</option>{entries.map((l) => <option key={l.id} value={l.id}>#{l.id} · {l.employee} · {l.completed} done / {l.rejected} rejected · {fmtDate(l.at, true)}</option>)}</Select></Field>
      <div className="grid grid-cols-2 gap-2"><Field label="Should be: done"><Input required type="number" min="0" value={done} onChange={(e) => setDone(e.target.value)} /></Field><Field label="Should be: rejected"><Input required type="number" min="0" value={rej} onChange={(e) => setRej(e.target.value)} /></Field></div>
      <Field label="What kind of mistake?"><Select required value={cls} onChange={(e) => setCls(e.target.value)}><option value="">Choose…</option>{classes.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}</Select></Field>
      <Field label="Reason (at least 5 characters)"><Textarea required minLength={5} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy} disabled={!logId || !cls || reason.trim().length < 5}>Submit correction</Button></div></form></DialogContent></Dialog>;
}
