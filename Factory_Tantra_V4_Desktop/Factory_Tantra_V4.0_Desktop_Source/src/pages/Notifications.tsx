import { useMemo, useState } from "react";
import { get, post, del } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Field, Input, Notice, Select, Spinner } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";
import { fmtDate } from "@/lib/utils";
import { useAuth } from "@/lib/auth";
import { SentMessages } from "@/components/SentMessages";

/** My notifications: filter, search, mark read / unread, delete one or many. Deleting only removes MY copy of the message - never the order, task or record it was about. */
export default function Notifications() {
  const [read, setRead] = useState(""); const [kind, setKind] = useState(""); const [q, setQ] = useState("");
  const l = useLoad(() => get<any[]>("/notifications", { limit: 300, read: read === "" ? undefined : read === "read", kind: kind || undefined, q: q.trim() || undefined }), [read, kind, q]);
  const all = useLoad(() => get<any[]>("/notifications", { limit: 300 }), []);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [confirm, setConfirm] = useState(false);
  const a = useAction();
  const { has } = useAuth();
  const rows = l.data || [];
  const kinds = useMemo(() => [...new Set((all.data || []).map((n) => n.kind))].sort(), [all.data]);
  const unread = (all.data || []).filter((n) => !n.is_read).length;
  const allSelected = rows.length > 0 && rows.every((n) => sel.has(n.id));
  const done = () => { setSel(new Set()); setConfirm(false); l.reload(); all.reload(); };
  const bulk = async (action: "read" | "unread" | "delete") => { const r: any = await a.run(() => post("/notifications/bulk", { action, ids: [...sel] }), action === "delete" ? "Deleted." : "Updated."); if (r) done(); };
  const one = async (n: any, what: "read" | "unread" | "delete") => { const r = await a.run(() => (what === "delete" ? del(`/notifications/${n.id}`) : post(`/notifications/${n.id}/${what}`))); if (r !== undefined) { l.reload(); all.reload(); } };
  const readAll = async () => { await a.run(() => post("/notifications/read-all"), "All marked as read."); done(); };
  return <div className="space-y-3"><PageHeader title="Notifications" sub={`${unread} unread`} help="owner-notifications"><Button variant="outline" onClick={readAll}>Mark all as read</Button></PageHeader>
    <ErrorNotice error={l.error || a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
    <div className="flex flex-wrap items-end gap-2">
      <Field label="Show"><Select aria-label="Read filter" value={read} onChange={(e) => { setRead(e.target.value); setSel(new Set()); }} className="w-32"><option value="">All</option><option value="unread">Unread</option><option value="read">Read</option></Select></Field>
      <Field label="Type"><Select aria-label="Type filter" value={kind} onChange={(e) => { setKind(e.target.value); setSel(new Set()); }} className="w-44"><option value="">All types</option>{kinds.map((k) => <option key={k} value={k}>{k.replace(/_/g, " ")}</option>)}</Select></Field>
      <Field label="Search"><Input aria-label="Search notifications" value={q} onChange={(e) => { setQ(e.target.value); setSel(new Set()); }} className="w-56" placeholder="title or text" /></Field>
    </div>
    {rows.length > 0 && <div className="flex flex-wrap items-center gap-2 rounded-md border bg-muted/30 px-3 py-2 text-sm">
      <label className="flex items-center gap-2"><input type="checkbox" aria-label="Select all" checked={allSelected} onChange={(e) => setSel(e.target.checked ? new Set(rows.map((n) => n.id)) : new Set())} />{sel.size ? `${sel.size} selected` : "Select all"}</label>
      {sel.size > 0 && <><Button size="sm" variant="outline" onClick={() => bulk("read")}>Mark read</Button><Button size="sm" variant="outline" onClick={() => bulk("unread")}>Mark unread</Button>
        {!confirm ? <Button size="sm" variant="destructive" onClick={() => setConfirm(true)}>Delete selected</Button> : <span className="flex items-center gap-2"><span>Delete {sel.size} message(s)? This only removes your copy.</span><Button size="sm" variant="destructive" onClick={() => bulk("delete")}>Yes, delete</Button><Button size="sm" variant="outline" onClick={() => setConfirm(false)}>Keep</Button></span>}</>}</div>}
    {l.loading ? <Spinner /> : <ul className="space-y-2" aria-label="Notifications">{rows.length === 0 && <li className="py-6 text-center text-sm text-muted-foreground">{read || kind || q ? "No notifications match these filters." : "You have no notifications."}</li>}
      {rows.map((n) => <li key={n.id} className={"flex gap-3 rounded-md border p-3 text-sm " + (n.is_read ? "opacity-70" : "border-primary/40 bg-primary/5")}>
        <input type="checkbox" className="mt-1" aria-label={`Select ${n.title}`} checked={sel.has(n.id)} onChange={(e) => { const s = new Set(sel); e.target.checked ? s.add(n.id) : s.delete(n.id); setSel(s); }} />
        <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><strong>{n.title}</strong>{!n.is_read && <Badge tone="info">new</Badge>}<Badge tone="neutral">{n.kind.replace(/_/g, " ")}</Badge><span className="ml-auto text-xs text-muted-foreground">{fmtDate(n.created_at, true)}</span></div>
          {n.body && <p className="mt-1 text-muted-foreground">{n.body}</p>}</div>
        <div className="flex shrink-0 flex-col gap-1"><Button size="sm" variant="outline" onClick={() => one(n, n.is_read ? "unread" : "read")}>{n.is_read ? "Mark unread" : "Mark read"}</Button><Button size="sm" variant="ghost" onClick={() => one(n, "delete")}>Delete</Button></div></li>)}</ul>}
    <p className="text-xs text-muted-foreground">Deleting a notification removes only your copy of the message. The order, task or record it was about is not changed.</p>
    {has("notifications.send") && <SentMessages />}</div>;
}
