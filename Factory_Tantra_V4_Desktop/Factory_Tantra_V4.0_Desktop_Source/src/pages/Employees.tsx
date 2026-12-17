import { useState } from "react";
import { del, get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Tabs } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtDate } from "@/lib/utils";
import { EmployeeEditor } from "@/components/EmployeeEditor";

type Mode = "active" | "deactivated" | "archived";

export default function Employees() {
  const { has } = useAuth();
  const [tab, setTab] = useState<Mode>("active");
  const list = useLoad(() => get<any[]>("/users", { status: tab }), [tab]);
  const roles = useLoad(() => get<any[]>("/roles"), []);
  const [creating, setCreating] = useState(false);
  const [confirm, setConfirm] = useState<{ kind: "deactivate" | "reactivate" | "archive" | "unarchive" | "delete"; u: any; check?: any } | null>(null);
  const [editing, setEditing] = useState<any | null>(null);
  const a = useAction();

  const ask = async (kind: any, u: any) => {
    let check; if (kind === "delete") check = await a.run(() => get(`/users/${u.id}/deletion-check`));
    if (kind === "delete" && !check) return;
    setConfirm({ kind, u, check });
  };
  const doIt = async () => {
    if (!confirm) return; const { kind, u } = confirm;
    const r = await a.run(() => (kind === "delete" ? del(`/users/${u.id}`) : post(`/users/${u.id}/${kind}`)), { deactivate: "Account deactivated: login blocked, sessions revoked, history kept.", reactivate: "Account reactivated.", archive: "Moved to Archived Employees.", unarchive: "Moved back to the list.", delete: "Account permanently deleted." }[kind]);
    if (r !== undefined || kind === "delete") { setConfirm(null); list.reload(); }
  };
  return (
    <div>
      <PageHeader title="Employees" sub="Accounts, deactivation and archive" help="admin-employees" tutorial="first-assignment">
        {has("employees.write") && <Button onClick={() => setCreating(true)}>New account</Button>}
      </PageHeader>
      <TutorialBanner id="first-assignment" />
      <Tabs value={tab} onChange={(t) => setTab(t as Mode)} tabs={[{ id: "active", label: "Active" }, { id: "deactivated", label: "Deactivated" }, { id: "archived", label: "Archived Employees" }]} />
      <div className="mt-3 space-y-3">
        <ErrorNotice error={list.error || a.error} />
        {a.ok && <Notice kind="success">{a.ok}</Notice>}
        {list.loading ? <Spinner /> : <DataTable csv={`employees-${tab}`} rows={list.data || []} empty={tab === "archived" ? "No archived employees." : "No employees in this view."}
          cols={[{ key: "full_name", label: "Name" }, { key: "username", label: "Username" }, { key: "role", label: "Role", render: (u) => <Badge tone={u.role === "owner" ? "info" : u.role === "developer" ? "warn" : "neutral"}>{u.role}</Badge> },
            { key: "department", label: "Department" }, { key: "job_title", label: "Job title" },
            ...(tab !== "active" ? [{ key: "deactivated_at", label: "Deactivated", render: (u: any) => fmtDate(u.deactivated_at) }] : []),
            { key: "actions", label: "", render: (u) => (
              <div className="flex flex-wrap gap-1">
                {has("employees.read") && <Button size="sm" variant="outline" onClick={() => setEditing(u)}>{has("employees.write") ? "Edit" : "View"}</Button>}
                {tab === "active" && has("users.deactivate") && <Button size="sm" variant="outline" onClick={() => ask("deactivate", u)}>Deactivate</Button>}
                {tab === "deactivated" && has("users.deactivate") && <><Button size="sm" onClick={() => ask("reactivate", u)}>Reactivate</Button><Button size="sm" variant="outline" onClick={() => ask("archive", u)}>Archive</Button></>}
                {tab === "archived" && has("users.deactivate") && <><Button size="sm" onClick={() => ask("reactivate", u)}>Reactivate</Button><Button size="sm" variant="outline" onClick={() => ask("unarchive", u)}>Unarchive</Button></>}
                {tab !== "active" && has("users.delete") && <Button size="sm" variant="destructive" onClick={() => ask("delete", u)}>Delete permanently</Button>}
              </div>) }]} />}
      </div>
      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent title={confirm ? `${confirm.kind[0].toUpperCase()}${confirm.kind.slice(1)}: ${confirm.u.full_name}` : ""} description="Review what will happen">
          {confirm && <div className="space-y-3 text-sm">
            {confirm.kind === "deactivate" && <p>Login is blocked, active sessions are revoked, unfinished assignments are released and no new work will be assigned. <strong>All history is kept</strong>; you can reactivate later.</p>}
            {confirm.kind === "reactivate" && <p>The same account (and its history) is restored with its role permissions.</p>}
            {confirm.kind === "archive" && <p>The account moves to Archived Employees. Nothing is deleted.</p>}
            {confirm.kind === "unarchive" && <p>The account returns to the Deactivated list.</p>}
            {confirm.kind === "delete" && (confirm.check?.can_delete
              ? <Notice kind="warning" title="Permanent deletion">{confirm.check.reason} This cannot be undone.</Notice>
              : <Notice kind="error" title="Deletion is blocked">{confirm.check?.reason} {confirm.check?.alternative}</Notice>)}
            <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setConfirm(null)}>Cancel</Button>
              {!(confirm.kind === "delete" && !confirm.check?.can_delete) && <Button variant={confirm.kind === "delete" ? "destructive" : "default"} onClick={doIt} loading={a.busy}>Confirm {confirm.kind}</Button>}</div>
          </div>}
        </DialogContent>
      </Dialog>
      <EmployeeEditor user={editing} onClose={() => setEditing(null)} onSaved={() => list.reload()} />
      <CreateUser open={creating} roles={roles.data || []} onClose={() => setCreating(false)} onDone={() => { setCreating(false); list.reload(); }} />
    </div>
  );
}

function CreateUser({ open, roles, onClose, onDone }: { open: boolean; roles: any[]; onClose: () => void; onDone: () => void }) {
  const a = useAction();
  const depts = useLoad(() => get<any[]>("/departments"), []);
  const titles = useLoad(() => get<any[]>("/job-titles"), []);
  const empty = { username: "", password: "", full_name: "", role: "employee", department_id: "", job_title_id: "" };
  const [f, setF] = useState(empty);
  const submit = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(() => post("/users", { ...f, department_id: f.department_id === "" ? null : Number(f.department_id), job_title_id: f.job_title_id === "" ? null : Number(f.job_title_id) })); if (r) { setF(empty); onDone(); } };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title="New account" description="Each person gets their own account. Developer accounts need a password of 12+ characters with letters and digits.">
        <form onSubmit={submit} className="space-y-3">
          {a.error && <Notice kind="error">{a.error}</Notice>}
          <Field label="Full name"><Input required value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="Username"><Input required value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
          <Field label="Temporary password"><Input required type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <Field label="Department"><Select value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })} className="w-full"><option value="">No department</option>{(depts.data || []).filter((d) => d.is_active !== false).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
          <Field label="Job title"><Select value={f.job_title_id} onChange={(e) => setF({ ...f, job_title_id: e.target.value })} className="w-full"><option value="">No job title</option>{(titles.data || []).filter((t) => t.is_active !== false).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>
          <Field label="Role"><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })} className="w-full">{roles.map((r) => <option key={r.name}>{r.name}</option>)}</Select></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="outline" onClick={onClose}>Cancel</Button><Button type="submit" loading={a.busy}>Create</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
