import { useMemo, useState } from "react";
import { get, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Field, Notice, Select, Spinner } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";

/** Permissions that are Owner-only by design. They can be granted on purpose, but only after an explicit confirmation. */
const OWNER_ONLY: Record<string, string> = {
  "finance.read": "Profitability and cost figures", "finance.write": "Editing prices and costs", "audit.read": "Audit logs",
  "xp.configure": "XP rules", "system.configure": "Roles, permissions and system settings",
};
const GROUPS: Record<string, string> = { orders: "Orders", inventory: "Inventory and sheets", employees: "People", users: "Accounts", tasks: "Task assignment", workflow: "Workflow",
  production: "Production", machines: "Machines", reports: "Reports", dashboard: "Dashboard", notifications: "Messages", audit: "Audit", system: "System", jobtitles: "Job titles",
  materials: "Materials", xp: "XP", skills: "Skills", finance: "Profitability", storage: "Storage", drawings: "Drawing Vault", inspection: "Quality", labels: "QR labels" };

/** Owner-only: decide what Admin (and Employee) may do. The Owner role itself is fixed and always has everything. */
export default function Roles() {
  const roles = useLoad(() => get<any[]>("/roles"), []);
  const perms = useLoad(() => get<any[]>("/permissions"), []);
  const [rid, setRid] = useState<number | null>(null);
  const [draft, setDraft] = useState<Set<string> | null>(null);
  const [ack, setAck] = useState(false);
  const a = useAction();
  const editable = (roles.data || []).filter((r) => r.name !== "owner" && r.name !== "developer");
  const role = editable.find((r) => r.id === (rid ?? editable.find((x) => x.name === "admin")?.id ?? editable[0]?.id));
  const current: Set<string> = draft ?? new Set(role?.permissions || []);
  const original = useMemo(() => new Set<string>(role?.permissions || []), [role]);
  const added = [...current].filter((c) => !original.has(c)).sort(); const removed = [...original].filter((c) => !current.has(c)).sort();
  const risky = added.filter((c) => c in OWNER_ONLY);
  const grouped = useMemo(() => {
    const g: Record<string, any[]> = {};
    (perms.data || []).filter((p) => !p.code.startsWith("dev.")).forEach((p) => { (g[p.code.split(".")[0]] ||= []).push(p); });
    return Object.entries(g).sort((x, y) => (GROUPS[x[0]] || x[0]).localeCompare(GROUPS[y[0]] || y[0]));
  }, [perms.data]);
  const toggle = (code: string, on: boolean) => { const n = new Set(current); on ? n.add(code) : n.delete(code); setDraft(n); setAck(false); };
  const save = async () => {
    if (!role) return;
    const r = await a.run(() => put(`/roles/${role.id}/permissions`, { permissions: [...current] }), `Saved. The ${role.name} role is updated immediately for everyone with it.`);
    if (r) { setDraft(null); setAck(false); roles.reload(); }
  };
  return <div className="space-y-4"><PageHeader title="Roles & Permissions" sub="Decide what Admin and Employee may do. Changes apply immediately and are recorded in the audit log." help="owner-settings" />
    <ErrorNotice error={roles.error || perms.error} />{a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
    {!roles.data || !perms.data ? <Spinner /> : <>
      <div className="flex flex-wrap items-end gap-3"><Field label="Role"><Select aria-label="Role" value={role?.id ?? ""} onChange={(e) => { setRid(Number(e.target.value)); setDraft(null); setAck(false); a.clear(); }} className="w-48">{editable.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field>
        <p className="pb-2 text-xs text-muted-foreground">The Owner role always keeps every permission and cannot be edited here.</p></div>
      {role?.name === "employee" && <Notice kind="warning" title="Employee role">Employees only need their own work. Giving more can expose other people's data or management functions.</Notice>}
      <div className="grid gap-3 md:grid-cols-2">{grouped.map(([g, items]) => <fieldset key={g} className="rounded-md border p-3"><legend className="px-1 text-sm font-medium">{GROUPS[g] || g}</legend>
        <ul className="space-y-1.5 text-sm">{items.map((p) => <li key={p.code}><label className="flex items-start gap-2"><input type="checkbox" className="mt-1" aria-label={p.code} checked={current.has(p.code)} onChange={(e) => toggle(p.code, e.target.checked)} />
          <span><span className="font-mono text-xs">{p.code}</span>{p.code in OWNER_ONLY && <Badge tone="warn" className="ml-2">Owner-only by default</Badge>}<br /><span className="text-xs text-muted-foreground">{p.description}</span></span></label></li>)}</ul></fieldset>)}</div>
      {(added.length > 0 || removed.length > 0) && <div className="sticky bottom-2 space-y-2 rounded-md border bg-background p-3 shadow-lg">
        <p className="text-sm"><strong>Unsaved changes for {role?.name}:</strong> {added.length > 0 && <span className="text-success">+{added.length} granted ({added.join(", ")})</span>} {removed.length > 0 && <span className="text-destructive">−{removed.length} removed ({removed.join(", ")})</span>}</p>
        {risky.length > 0 && <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={ack} onChange={(e) => setAck(e.target.checked)} />
          <span>I understand this gives <strong>{role?.name}</strong> access to Owner-only areas: {risky.map((c) => OWNER_ONLY[c]).join("; ")}.</span></label>}
        <div className="flex gap-2"><Button onClick={save} loading={a.busy} disabled={risky.length > 0 && !ack}>Save changes</Button><Button variant="outline" onClick={() => { setDraft(null); setAck(false); }}>Discard</Button></div></div>}
    </>}</div>;
}
