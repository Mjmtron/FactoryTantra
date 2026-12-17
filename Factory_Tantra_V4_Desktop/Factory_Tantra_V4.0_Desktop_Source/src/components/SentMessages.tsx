import { useState } from "react";
import { del, get, patch, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Button, Field, Input, Notice, Select } from "@/components/ui";
import { fmtDate } from "@/lib/utils";

/** v4.3 desktop parity with mobile: send a message to a role, a department or chosen people, and edit / unsend what I sent. */
export function SentMessages() {
  const sent = useLoad(() => get<any[]>("/notifications/sent"), []);
  const roles = useLoad(() => get<any[]>("/roles"), []);
  const depts = useLoad(() => get<any[]>("/departments"), []);
  const [f, setF] = useState({ title: "", body: "", role: "", department_id: "" });
  const [editing, setEditing] = useState<{ id: string; title: string; body: string } | null>(null);
  const a = useAction();
  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await a.run(() => post("/notifications/send", { kind: "message", title: f.title, body: f.body, user_ids: [], role: f.role || null, department_id: f.department_id ? Number(f.department_id) : null }), "Message sent.");
    if (r) { setF({ title: "", body: "", role: "", department_id: "" }); sent.reload(); }
  };
  const unsend = async (m: any) => { const r = await a.run(async () => { await del(`/notifications/sent/${m.message_id}`); return true; }, "Message removed from every inbox."); if (r) sent.reload(); };
  const save = async () => { if (!editing) return; const r = await a.run(() => patch(`/notifications/sent/${editing.id}`, { title: editing.title, body: editing.body }), "Message updated for everyone."); if (r) { setEditing(null); sent.reload(); } };
  return (
    <div className="space-y-3 rounded-md border p-3">
      <h3 className="font-semibold">Send a message</h3>
      {a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <form onSubmit={send} className="grid grid-cols-2 gap-3">
        <Field label="Title"><Input required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="To role"><Select className="w-full" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="">-</option>{(roles.data || []).map((r) => <option key={r.name}>{r.name}</option>)}</Select></Field>
          <Field label="To department"><Select className="w-full" value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}><option value="">-</option>{(depts.data || []).filter((d) => d.is_active !== false).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        </div>
        <div className="col-span-2"><Field label="Message"><Input value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></Field></div>
        <div className="col-span-2 flex justify-end"><Button type="submit" loading={a.busy} disabled={!f.role && !f.department_id}>Send</Button></div>
      </form>
      <h4 className="text-sm font-semibold">Messages I sent</h4>
      {(sent.data || []).length === 0 ? <p className="text-sm text-muted-foreground">Nothing sent yet.</p> : (
        <ul className="space-y-2 text-sm">{(sent.data || []).map((m) => (
          <li key={m.message_id} className="rounded-md border p-2">
            {editing?.id === m.message_id ? (
              <div className="space-y-2"><Input value={editing?.title ?? ""} onChange={(e) => setEditing((p) => (p ? { ...p, title: e.target.value } : p))} /><Input value={editing?.body ?? ""} onChange={(e) => setEditing((p) => (p ? { ...p, body: e.target.value } : p))} />
                <div className="flex gap-2"><Button size="sm" onClick={save} loading={a.busy}>Save</Button><Button size="sm" variant="outline" onClick={() => setEditing(null)}>Cancel</Button></div></div>
            ) : (
              <div className="flex items-start gap-2"><div className="min-w-0 flex-1"><strong>{m.title}</strong> <span className="text-xs text-muted-foreground">{fmtDate(m.created_at, true)} · read by {m.read_by} of {m.recipients}</span>{m.body && <p className="text-muted-foreground">{m.body}</p>}</div>
                <Button size="sm" variant="outline" onClick={() => setEditing({ id: m.message_id, title: m.title, body: m.body || "" })}>Edit</Button><Button size="sm" variant="destructive" onClick={() => unsend(m)}>Unsend</Button></div>
            )}
          </li>))}</ul>)}
    </div>
  );
}
