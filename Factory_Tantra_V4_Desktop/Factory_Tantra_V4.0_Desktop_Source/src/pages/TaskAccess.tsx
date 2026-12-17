import { useState } from "react";
import { del, get, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner } from "@/components/ui";
import { ErrorNotice } from "@/components/Page";

/** Open ONE task to one more department. It only adds access (the process's own people keep it); a reason is required and recorded. */
export function TaskAccessDialog({ task, onClose, onChanged }: { task: any | null; onClose: () => void; onChanged: () => void }) {
  const id = task?.id ?? task?.task_id;
  const cur = useLoad(() => (id ? get<any[]>(`/tasks/${id}/departments`) : Promise.resolve([])), [id]);
  const depts = useLoad(() => (id ? get<any[]>("/departments") : Promise.resolve([])), [id]);
  const [dept, setDept] = useState("");
  const [reason, setReason] = useState("");
  const [rmReason, setRmReason] = useState("");
  const a = useAction();
  const taken = new Set((cur.data || []).map((x) => x.department_id));
  const choices = (depts.data || []).filter((d) => d.is_active !== false && !taken.has(d.id));
  const add = async () => { const r = await a.run(() => put(`/tasks/${id}/departments`, { department_id: Number(dept), reason: reason.trim() }), "Task opened to the department. Its members were notified."); if (r) { setDept(""); setReason(""); cur.reload(); onChanged(); } };
  const remove = async (d: any) => { const r = await a.run(() => del(`/tasks/${id}/departments/${d.department_id}?reason=${encodeURIComponent(rmReason.trim())}`), "Extra access removed. People who already worked on it stay on the task."); if (r) { setRmReason(""); cur.reload(); onChanged(); } };
  return (
    <Dialog open={!!task} onOpenChange={(o) => { if (!o) { a.clear(); onClose(); } }}>
      <DialogContent title="Open this task to another department" description={task ? `${task.process || task.stage} · ${task.component || ""}` : ""} className="w-[min(96vw,640px)]">
        <ErrorNotice error={a.error || cur.error} />
        {a.ok && <Notice kind="success">{a.ok}</Notice>}
        <Notice kind="info">This only <strong>adds</strong> access for this one task. The department that normally does it keeps it, so the work can never get stuck. Members of the added department can take it and update it.</Notice>
        {cur.loading ? <Spinner /> : <div className="space-y-3">
          {(cur.data || []).length > 0 && <div className="space-y-2"><p className="text-sm font-medium">Also open to</p>
            {(cur.data || []).map((d) => <div key={d.department_id} className="flex items-center justify-between gap-2 rounded border p-2 text-sm"><span><Badge tone="info">{d.department}</Badge> <span className="text-muted-foreground">{d.reason}{d.added_by ? ` · ${d.added_by}` : ""}</span></span>
              <Button size="sm" variant="outline" disabled={rmReason.trim().length < 3} onClick={() => remove(d)}>Remove</Button></div>)}
            <Field label="Reason for removing (required)"><Input value={rmReason} onChange={(e) => setRmReason(e.target.value)} placeholder="e.g. Design team is back" /></Field></div>}
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Department"><Select className="w-full" value={dept} onChange={(e) => setDept(e.target.value)}><option value="">Choose…</option>{choices.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
            <Field label="Reason (required)"><Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Laser team is overloaded" /></Field></div>
          <div className="flex justify-end"><Button onClick={add} loading={a.busy} disabled={!dept || reason.trim().length < 3}>Open to this department</Button></div>
        </div>}
      </DialogContent>
    </Dialog>
  );
}
