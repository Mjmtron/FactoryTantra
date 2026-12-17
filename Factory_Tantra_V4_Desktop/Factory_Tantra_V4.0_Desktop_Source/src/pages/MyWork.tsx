import { useState } from "react";
import { get, post, blobUrl } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Textarea } from "@/components/ui";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { ProgressBar } from "./Orders";
import { fmtDate } from "@/lib/utils";

/** Employee mode: assigned work, what to do, update progress, report a problem, open the drawing, see XP and achievements. */
export default function MyWork() {
  const { user } = useAuth();
  const mine = useLoad(() => get<any[]>("/tasks/mine"), []);
  const avail = useLoad(() => get<any[]>("/tasks/available").catch(() => []), []);
  const xp = useLoad(() => get<any>("/xp/me").catch(() => null), []);
  const pend = useLoad(() => get<any>("/xp/pending").catch(() => null), []);
  const ach = useLoad(() => get<any>("/achievements/me").catch(() => null), []);
  const [upd, setUpd] = useState<any | null>(null);
  const [issue, setIssue] = useState<any | null>(null);
  const [pdf, setPdf] = useState<string | null>(null);
  const [team, setTeam] = useState<any | null>(null);
  const a = useAction();
  const reload = () => { mine.reload(); avail.reload(); xp.reload(); pend.reload(); };
  const start = async (t: any) => { await a.run(() => post(`/tasks/${t.id}/start`), "Task started."); reload(); };
  const claim = async (t: any) => { await a.run(() => post(`/tasks/${t.id}/claim`), t.shared ? "You joined this task. Your department can see it and everyone can log progress." : "You took this task. Others in your department can still join and continue it."); reload(); };
  const drawing = async (t: any) => { const u = await a.run(() => blobUrl(`/drawings/components/${t.component_id}/file`)); if (u) setPdf(u); };
  return (
    <div className="space-y-4">
      <PageHeader title="My Work" sub="Your tasks and your department's shared work" help="employee-my-work" tutorial="employee-first-task" />
      <TutorialBanner id="employee-first-task" />
      <ErrorNotice error={mine.error || a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      {xp.data?.enabled && <Card><CardContent className="flex flex-wrap items-center gap-4 p-4 text-sm" data-testid="xp-card"><span>XP <strong>{xp.data.balances?.total ?? 0}</strong></span>
        {user?.level != null && <span>Level <strong>{user.level}</strong></span>}
        {pend.data?.enabled && (pend.data.carried_over_total > 0 || (pend.data.open_stages || []).length > 0) && <span className="text-muted-foreground" data-testid="pending-xp" title={pend.data.note}>Coming: {pend.data.carried_over_total > 0 && <><strong>{pend.data.carried_over_total}</strong> XP carried over{(pend.data.open_stages || []).length > 0 ? " + " : ""}</>}{(pend.data.open_stages || []).length > 0 && <>about <strong>{pend.data.open_stages.reduce((n: number, x: any) => n + x.estimated_xp, 0)}</strong> XP when your open stages finish</>}</span>}
        {Array.isArray(ach.data) && <span className="text-muted-foreground">Achievements earned: {ach.data.filter((a: any) => a.earned).length} of {ach.data.length}</span>}</CardContent></Card>}
      {mine.loading ? <Spinner /> : (mine.data || []).length === 0 ? <Notice kind="info" title="No tasks yet">Work for your department appears below. Join a task to take part; anyone in the department can continue and finish it.</Notice> : (
        <div className="grid gap-3 lg:grid-cols-2" aria-label="My tasks">
          {mine.data!.map((t) => (
            <Card key={t.id}><CardHeader><CardTitle>{t.process}</CardTitle><Badge tone={t.status === "in_progress" || t.status === "partially_completed" ? "info" : t.status === "on_hold" || t.status === "blocked" ? "warn" : "neutral"}>{t.status.replace("_", " ")}</Badge></CardHeader><CardContent className="space-y-2 text-sm">
              <p className="font-medium">{t.component || `Part #${t.component_id ?? t.id}`}</p>
              {t.order_number && <p className="text-xs text-muted-foreground">Order {t.order_number}{t.delivery_deadline ? ` · due ${fmtDate(t.delivery_deadline)}` : ""}</p>}
              <ProgressBar v={t.effective_required ? (t.completed_qty / t.effective_required) * 100 : 0} />
              <p>{t.completed_qty} of {t.effective_required} done · <strong>{t.pending_qty}</strong> left</p>
              {t.blocked_reason && <Notice kind="warning">{t.blocked_reason}</Notice>}
              <div className="flex flex-wrap gap-2">
                {(t.status === "not_started" || t.status === "assigned") && t.can_start && <Button size="sm" onClick={() => start(t)}>Start</Button>}
                {(t.status === "in_progress" || t.status === "partially_completed") && <Button size="sm" onClick={() => setUpd(t)}>Update progress</Button>}
                {t.component_id && <Button size="sm" variant="outline" onClick={() => drawing(t)}>Open drawing</Button>}
                <Button size="sm" variant="outline" onClick={() => setTeam(t)}>Team &amp; history</Button>
                <Button size="sm" variant="ghost" onClick={() => setIssue(t)}>Report a problem</Button></div></CardContent></Card>))}
        </div>)}
      {(avail.data || []).length > 0 && <Card><CardHeader><CardTitle>Department work you can take part in</CardTitle></CardHeader><CardContent className="space-y-2">
        {avail.data!.slice(0, 8).map((t) => <div key={t.id} className="flex items-center justify-between rounded border p-2 text-sm"><span>{t.process} · {t.component || `#${t.id}`} ({t.pending_qty} pcs){t.shared && <Badge tone="info" className="ml-2">{t.participants} working</Badge>}</span><Button size="sm" variant="outline" onClick={() => claim(t)}>{t.shared ? "Join" : "Take"}</Button></div>)}</CardContent></Card>}
      <UpdateDialog task={upd} onClose={() => setUpd(null)} onDone={() => { setUpd(null); reload(); }} />
      <IssueDialog task={issue} onClose={() => setIssue(null)} />
      <TeamDialog task={team} onClose={() => setTeam(null)} />
      <Dialog open={!!pdf} onOpenChange={(o) => { if (!o && pdf) { URL.revokeObjectURL(pdf); setPdf(null); } }}><DialogContent title="Drawing" className="w-[min(96vw,1000px)]">{pdf && <iframe title="Drawing PDF" src={pdf} className="h-[75vh] w-full rounded border" />}</DialogContent></Dialog>
    </div>
  );
}

function UpdateDialog({ task, onClose, onDone }: { task: any; onClose: () => void; onDone: () => void }) {
  const [done, setDone] = useState("0"); const [rej, setRej] = useState("0"); const [note, setNote] = useState("");
  const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/tasks/${task.id}/progress`, { completed: Number(done), rejected: Number(rej), note, client_op_id: crypto.randomUUID() })); if (r) { setDone("0"); setRej("0"); setNote(""); onDone(); } };
  return <Dialog open={!!task} onOpenChange={(o) => !o && onClose()}><DialogContent title="Update progress" description={task?.process}>
    <form onSubmit={submit} className="space-y-3">{a.error && <Notice kind="error">{a.error}</Notice>}
      <div className="grid grid-cols-2 gap-3"><Field label="Pieces finished now"><Input type="number" min="0" value={done} onChange={(e) => setDone(e.target.value)} /></Field><Field label="Pieces rejected"><Input type="number" min="0" value={rej} onChange={(e) => setRej(e.target.value)} /></Field></div>
      <Field label="Note (optional)"><Input value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Save</Button></div></form></DialogContent></Dialog>;
}

function IssueDialog({ task, onClose }: { task: any; onClose: () => void }) {
  const [kind, setKind] = useState("other"); const [text, setText] = useState("");
  const a = useAction();
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post(`/tasks/${task.id}/report-issue`, { kind, description: text }), "Problem reported. Your supervisor has been notified."); if (r) { setText(""); } };
  return <Dialog open={!!task} onOpenChange={(o) => { if (!o) { a.clear(); onClose(); } }}><DialogContent title="Report a problem" description={task?.process}>
    <form onSubmit={submit} className="space-y-3">{a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <Field label="What kind of problem?"><Select value={kind} onChange={(e) => setKind(e.target.value)} className="w-full"><option value="quality">Quality</option><option value="material">Material</option><option value="drawing">Drawing</option><option value="safety">Safety</option><option value="other">Other</option></Select></Field>
      <Field label="Describe it"><Textarea required minLength={3} value={text} onChange={(e) => setText(e.target.value)} /></Field>
      <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Close</Button><Button type="submit" loading={a.busy}>Send report</Button></div></form></DialogContent></Dialog>;
}

/** Who is working on a task, what each person did (append-only history), and bringing a colleague on. There is no "leave". */
function TeamDialog({ task, onClose }: { task: any; onClose: () => void }) {
  const id = task?.id;
  const ps = useLoad(() => (id ? get<any[]>(`/tasks/${id}/participants`) : Promise.resolve([])), [id]);
  const logs = useLoad(() => (id ? get<any[]>(`/tasks/${id}/logs`).catch(() => []) : Promise.resolve([])), [id]);
  const col = useLoad(() => (id ? get<any[]>(`/tasks/${id}/colleagues`).catch(() => []) : Promise.resolve([])), [id]);
  const [who, setWho] = useState("");
  const a = useAction();
  const share = async () => { if (!who) return; const r = await a.run(() => post(`/tasks/${id}/share`, { user_id: Number(who) }), "Shared. They can now see and update this task."); if (r) { setWho(""); ps.reload(); col.reload(); } };
  return <Dialog open={!!task} onOpenChange={(o) => { if (!o) { a.clear(); onClose(); } }}><DialogContent title="Team & history" description={task ? `${task.process} · ${task.component || ""}` : ""} className="w-[min(96vw,720px)]">
    <div className="space-y-4 text-sm">{a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <div><p className="mb-1 font-medium">Working on this</p>
        {ps.loading ? <Spinner /> : <table className="w-full text-left text-xs"><thead className="text-muted-foreground"><tr><th className="py-1">Employee</th><th>Joined</th><th>Done</th><th>Rejected</th><th>Last update</th></tr></thead>
          <tbody>{(ps.data || []).map((p) => <tr key={p.user_id} className="border-t"><td className="py-1">{p.name}{p.is_lead && <Badge tone="neutral" className="ml-1">first</Badge>}</td><td>{p.joined_via.replace("_", " ")}</td><td>{p.completed}</td><td>{p.rejected}</td><td>{p.last_update ? fmtDate(p.last_update, true) : "–"}</td></tr>)}</tbody></table>}
        <p className="mt-1 text-xs text-muted-foreground">Anyone in the department can continue this task. Joining cannot be undone, so everyone's work stays on record.</p></div>
      <div><p className="mb-1 font-medium">Activity</p>
        {(logs.data || []).length === 0 ? <p className="text-xs text-muted-foreground">No updates yet.</p> : <ul className="max-h-48 space-y-1 overflow-auto text-xs">{logs.data!.map((l) => <li key={l.id} className="rounded border p-1.5"><strong>{l.employee || `#${l.user_id}`}</strong> · {l.completed ? `+${l.completed} done` : ""}{l.rejected ? ` +${l.rejected} rejected` : ""}{l.status_after && l.status_before !== l.status_after ? ` · ${String(l.status_before ?? "assigned").replace("_", " ")} → ${String(l.status_after).replace("_", " ")}` : ""}{l.note ? ` · "${l.note}"` : ""} <span className="text-muted-foreground">· {fmtDate(l.at, true)}</span></li>)}</ul>}</div>
      {(col.data || []).length > 0 && <div className="flex items-end gap-2"><Field label="Bring a colleague onto this task"><Select value={who} onChange={(e) => setWho(e.target.value)} className="w-64"><option value="">Choose…</option>{col.data!.map((c) => <option key={c.user_id} value={c.user_id}>{c.name}</option>)}</Select></Field><Button size="sm" onClick={share} disabled={!who} loading={a.busy}>Share</Button></div>}
    </div></DialogContent></Dialog>;
}
