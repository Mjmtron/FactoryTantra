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
  const ach = useLoad(() => get<any>("/achievements/me").catch(() => null), []);
  const [upd, setUpd] = useState<any | null>(null);
  const [issue, setIssue] = useState<any | null>(null);
  const [pdf, setPdf] = useState<string | null>(null);
  const a = useAction();
  const reload = () => { mine.reload(); avail.reload(); xp.reload(); };
  const start = async (t: any) => { await a.run(() => post(`/tasks/${t.id}/start`), "Task started."); reload(); };
  const claim = async (t: any) => { await a.run(() => post(`/tasks/${t.id}/claim`), "Task claimed: it is now yours."); reload(); };
  const drawing = async (t: any) => { const u = await a.run(() => blobUrl(`/drawings/components/${t.component_id}/file`)); if (u) setPdf(u); };
  return (
    <div className="space-y-4">
      <PageHeader title="My Work" sub="Your assigned tasks" help="employee-my-work" tutorial="employee-first-task" />
      <TutorialBanner id="employee-first-task" />
      <ErrorNotice error={mine.error || a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      {xp.data?.enabled && <Card><CardContent className="flex flex-wrap items-center gap-4 p-4 text-sm" data-testid="xp-card"><span>XP <strong>{xp.data.balances?.total ?? 0}</strong></span>
        {user?.level != null && <span>Level <strong>{user.level}</strong></span>}
        {Array.isArray(ach.data) && <span className="text-muted-foreground">Achievements earned: {ach.data.filter((a: any) => a.earned).length} of {ach.data.length}</span>}</CardContent></Card>}
      {mine.loading ? <Spinner /> : (mine.data || []).length === 0 ? <Notice kind="info" title="No tasks assigned to you">New work appears here when it is assigned. You can also claim available work below.</Notice> : (
        <div className="grid gap-3 lg:grid-cols-2" aria-label="My tasks">
          {mine.data!.map((t) => (
            <Card key={t.id}><CardHeader><CardTitle>{t.process}</CardTitle><Badge tone={t.status === "in_progress" ? "info" : t.status === "on_hold" || t.status === "blocked" ? "warn" : "neutral"}>{t.status.replace("_", " ")}</Badge></CardHeader><CardContent className="space-y-2 text-sm">
              <p className="font-medium">{t.component || `Part #${t.component_id ?? t.id}`}</p>
              {t.order_number && <p className="text-xs text-muted-foreground">Order {t.order_number}{t.delivery_deadline ? ` · due ${fmtDate(t.delivery_deadline)}` : ""}</p>}
              <ProgressBar v={t.effective_required ? (t.completed_qty / t.effective_required) * 100 : 0} />
              <p>{t.completed_qty} of {t.effective_required} done · <strong>{t.pending_qty}</strong> left</p>
              {t.blocked_reason && <Notice kind="warning">{t.blocked_reason}</Notice>}
              <div className="flex flex-wrap gap-2">
                {(t.status === "not_started" || t.status === "assigned") && t.can_start && <Button size="sm" onClick={() => start(t)}>Start</Button>}
                {t.status === "in_progress" && <Button size="sm" onClick={() => setUpd(t)}>Update progress</Button>}
                {t.component_id && <Button size="sm" variant="outline" onClick={() => drawing(t)}>Open drawing</Button>}
                <Button size="sm" variant="ghost" onClick={() => setIssue(t)}>Report a problem</Button></div></CardContent></Card>))}
        </div>)}
      {(avail.data || []).length > 0 && <Card><CardHeader><CardTitle>Available work you can claim</CardTitle></CardHeader><CardContent className="space-y-2">
        {avail.data!.slice(0, 8).map((t) => <div key={t.id} className="flex items-center justify-between rounded border p-2 text-sm"><span>{t.process} · {t.component || `#${t.id}`} ({t.pending_qty} pcs)</span><Button size="sm" variant="outline" onClick={() => claim(t)}>Claim</Button></div>)}</CardContent></Card>}
      <UpdateDialog task={upd} onClose={() => setUpd(null)} onDone={() => { setUpd(null); reload(); }} />
      <IssueDialog task={issue} onClose={() => setIssue(null)} />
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
