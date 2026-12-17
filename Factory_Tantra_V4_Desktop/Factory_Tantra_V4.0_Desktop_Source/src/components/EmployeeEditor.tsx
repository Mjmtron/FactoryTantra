import { useEffect, useState } from "react";
import { get, patch, put } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Tabs } from "@/components/ui";
import { fmtDate } from "@/lib/utils";

/** v4.3 full employee management from the desktop: profile (department, job title), work preferences, history and
 *  contribution, access (role, production participation, password). Every save goes to the same backend endpoints as
 *  mobile, so the phones see the change on their next refresh. Role changes are owner-only (the server enforces it). */
export function EmployeeEditor({ user, onClose, onSaved }: { user: any | null; onClose: () => void; onSaved: () => void }) {
  const { has, user: me } = useAuth() as any;
  const [tab, setTab] = useState("profile");
  useEffect(() => { if (user) setTab("profile"); }, [user?.id]);
  const canWrite = has("employees.write");
  return (
    <Dialog open={!!user} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={user ? `${user.full_name} (${user.role})` : ""} description="Profile, work preferences, history and access" className="max-w-3xl">
        {user && <div className="space-y-3">
          <Tabs value={tab} onChange={setTab} tabs={[{ id: "profile", label: "Profile" }, { id: "work", label: "Work preferences" }, { id: "history", label: "History & contribution" }, { id: "access", label: "Access" }]} />
          {tab === "profile" && <ProfileTab user={user} canWrite={canWrite} onSaved={onSaved} />}
          {tab === "work" && <WorkTab user={user} canWrite={canWrite} onSaved={onSaved} />}
          {tab === "history" && <HistoryTab user={user} />}
          {tab === "access" && <AccessTab user={user} canWrite={canWrite} isOwner={me?.role === "owner"} onSaved={onSaved} />}
        </div>}
      </DialogContent>
    </Dialog>
  );
}

function ProfileTab({ user, canWrite, onSaved }: any) {
  const depts = useLoad(() => get<any[]>("/departments"), []);
  const titles = useLoad(() => get<any[]>("/job-titles"), []);
  const [f, setF] = useState({ full_name: user.full_name, username: user.username, department_id: user.department_id ?? "", job_title_id: user.job_title_id ?? "", workstation: user.workstation ?? "", phone: user.phone ?? "" });
  const [availability, setAvailability] = useState(user.availability ?? "available");
  const a = useAction();
  const save = async () => {
    const body: any = { full_name: f.full_name, username: f.username, workstation: f.workstation, phone: f.phone,
      department_id: f.department_id === "" ? null : Number(f.department_id), job_title_id: f.job_title_id === "" ? null : Number(f.job_title_id) };
    const r = await a.run(async () => { await patch(`/users/${user.id}`, body); if (availability !== user.availability) await put(`/users/${user.id}/availability`, { availability }); return true; }, "Saved. Phones update on their next refresh.");
    if (r) onSaved();
  };
  if (depts.loading || titles.loading) return <Spinner />;
  return (
    <div className="space-y-3">
      {a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Full name"><Input disabled={!canWrite} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></Field>
        <Field label="Username"><Input disabled={!canWrite} value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
        <Field label="Department"><Select disabled={!canWrite} className="w-full" value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}>
          <option value="">No department</option>{(depts.data || []).filter((d) => d.is_active !== false || d.id === user.department_id).map((d) => <option key={d.id} value={d.id}>{d.name}{d.is_active === false ? " (inactive)" : ""}</option>)}</Select></Field>
        <Field label="Job title"><Select disabled={!canWrite} className="w-full" value={f.job_title_id} onChange={(e) => setF({ ...f, job_title_id: e.target.value })}>
          <option value="">No job title</option>{(titles.data || []).filter((t) => t.is_active !== false || t.id === user.job_title_id).map((t) => <option key={t.id} value={t.id}>{t.name}{t.is_active === false ? " (inactive)" : ""}</option>)}</Select></Field>
        <Field label="Workstation"><Input disabled={!canWrite} value={f.workstation} onChange={(e) => setF({ ...f, workstation: e.target.value })} /></Field>
        <Field label="Phone"><Input disabled={!canWrite} value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field>
        <Field label="Availability"><Select disabled={!canWrite} className="w-full" value={availability} onChange={(e) => setAvailability(e.target.value)}>
          {["available", "busy", "on_leave", "unavailable"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select></Field>
      </div>
      {canWrite && <div className="flex justify-end"><Button onClick={save} loading={a.busy}>Save profile</Button></div>}
    </div>
  );
}

function WorkTab({ user, canWrite, onSaved }: any) {
  const prefs = useLoad(() => get<any>(`/users/${user.id}/preferences`), [user.id]);
  const procs = useLoad(() => get<any[]>("/processes"), []);
  const [f, setF] = useState<any>(null);
  const a = useAction();
  useEffect(() => { if (prefs.data) setF({ primary: prefs.data.primary_process_id ?? "", secondary: prefs.data.secondary_process_id ?? "", other: prefs.data.other_process_ids || [], auto: prefs.data.auto_assign_enabled, max: prefs.data.max_active_tasks }); }, [prefs.data]);
  if (prefs.loading || procs.loading || !f) return <Spinner />;
  if (prefs.data && prefs.data.applicable === false) return <Notice kind="info">This account does not take part in production, so it has no task preferences. The owner can switch production participation on under Access.</Notice>;
  const list = procs.data || [];
  const save = async () => {
    const r = await a.run(() => put(`/users/${user.id}/preferences`, { primary_process_id: f.primary === "" ? null : Number(f.primary), secondary_process_id: f.secondary === "" ? null : Number(f.secondary),
      other_process_ids: f.other.filter((x: number) => x !== Number(f.primary) && x !== Number(f.secondary)), auto_assign_enabled: f.auto, max_active_tasks: Number(f.max) }), "Preferences saved.");
    if (r) onSaved();
  };
  const opt = (v: any, set: (x: string) => void, label: string) => <Field label={label}><Select disabled={!canWrite} className="w-full" value={v} onChange={(e) => set(e.target.value)}><option value="">None</option>{list.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select></Field>;
  return (
    <div className="space-y-3">
      {a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <p className="text-xs text-muted-foreground">Preferences only rank people who are already eligible through their job title or department; they never grant eligibility.</p>
      <div className="grid grid-cols-2 gap-3">
        {opt(f.primary, (x) => setF({ ...f, primary: x }), "Primary task")}
        {opt(f.secondary, (x) => setF({ ...f, secondary: x }), "Secondary task")}
        <Field label="Other tasks"><div className="flex flex-wrap gap-2">{list.map((p) => (
          <label key={p.id} className="flex items-center gap-1 text-xs"><input type="checkbox" disabled={!canWrite} checked={f.other.includes(p.id)} onChange={(e) => setF({ ...f, other: e.target.checked ? [...f.other, p.id] : f.other.filter((x: number) => x !== p.id) })} />{p.name}</label>))}</div></Field>
        <div className="space-y-3">
          <Field label="Maximum active tasks"><Input disabled={!canWrite} type="number" min={1} max={50} value={f.max} onChange={(e) => setF({ ...f, max: e.target.value })} /></Field>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" disabled={!canWrite} checked={f.auto} onChange={(e) => setF({ ...f, auto: e.target.checked })} />Include in automatic assignment</label>
        </div>
      </div>
      {canWrite && <div className="flex justify-end"><Button onClick={save} loading={a.busy}>Save preferences</Button></div>}
    </div>
  );
}

function HistoryTab({ user }: any) {
  const p = useLoad(() => get<any>(`/users/${user.id}/profile`), [user.id]);
  if (p.loading) return <Spinner />;
  if (p.error || !p.data) return <Notice kind="error">{p.error?.message || "Could not load the history"}</Notice>;
  const d = p.data;
  const rows = ["today", "week", "month", "all"].map((k) => ({ k, ...d.stats[k] }));
  return (
    <div className="space-y-4 text-sm">
      <div className="grid grid-cols-4 gap-2">{rows.map((r) => (
        <div key={r.k} className="rounded-md border p-2"><div className="text-xs uppercase text-muted-foreground">{r.k === "all" ? "All time" : r.k}</div>
          <div className="text-lg font-semibold">{r.pieces} pcs</div><div className="text-xs text-muted-foreground">{r.updates} updates · {r.rejected} rejected{r.quality_pct != null ? ` · ${r.quality_pct}% quality` : ""}</div></div>))}</div>
      {d.gamification.xp_enabled && <p>Level {d.gamification.level} · {d.gamification.xp} XP · streak {d.gamification.streak_days} days · rank {d.gamification.rank}/{d.gamification.team_size}</p>}
      <div><h4 className="mb-1 font-semibold">Contribution by stage</h4>{d.stages.length ? <ul className="grid grid-cols-2 gap-x-6">{d.stages.map((s: any) => <li key={s.stage} className="flex justify-between"><span>{s.stage}</span><span>{s.pieces} pcs{s.rejected ? ` (${s.rejected} rejected)` : ""}</span></li>)}</ul> : <p className="text-muted-foreground">No production recorded yet.</p>}</div>
      <div><h4 className="mb-1 font-semibold">Open tasks ({d.tasks.open.length})</h4>{d.tasks.open.length ? <ul>{d.tasks.open.map((t: any) => <li key={t.task_id}>{t.order_number} · {t.stage} · {t.component} <Badge>{t.status}</Badge></li>)}</ul> : <p className="text-muted-foreground">None.</p>}</div>
      <div><h4 className="mb-1 font-semibold">Recent task history</h4>{d.recent_activity.length ? <table className="w-full text-xs"><thead><tr className="text-left text-muted-foreground"><th>When</th><th>Order</th><th>Stage</th><th>Part</th><th className="text-right">Done</th><th className="text-right">Rej.</th></tr></thead>
        <tbody>{d.recent_activity.map((r: any, i: number) => <tr key={i} className="border-t"><td>{fmtDate(r.at)}</td><td>{r.order}</td><td>{r.stage}</td><td>{r.component}</td><td className="text-right">{r.completed}</td><td className="text-right">{r.rejected}</td></tr>)}</tbody></table> : <p className="text-muted-foreground">No history.</p>}</div>
    </div>
  );
}

function AccessTab({ user, canWrite, isOwner, onSaved }: any) {
  const roles = useLoad(() => get<any[]>("/roles"), []);
  const [role, setRole] = useState(user.role);
  const [pw, setPw] = useState("");
  const a = useAction();
  if (roles.loading) return <Spinner />;
  const saveRole = async () => { const r = await a.run(() => patch(`/users/${user.id}`, { role, ...(role === "developer" && user.role !== "developer" ? { password: pw } : {}) }), "Role updated."); if (r) onSaved(); };
  const reset = async () => { const r = await a.run(() => patch(`/users/${user.id}`, { password: pw }), "Temporary password set; the person must choose a new one at next sign-in and all sessions were ended."); if (r) { setPw(""); onSaved(); } };
  const floor = async (enabled: boolean) => { const r = await a.run(() => put(`/users/${user.id}/floor-work`, { enabled }), enabled ? "This account now takes part in production." : "This account no longer takes part in production."); if (r) onSaved(); };
  const nonFloorRole = user.role === "owner" || user.role === "developer";
  return (
    <div className="space-y-4">
      {a.error && <Notice kind="error">{a.error}</Notice>}{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <div className="space-y-2">
        <Field label="Role"><Select disabled={!canWrite || !isOwner} className="w-full" value={role} onChange={(e) => setRole(e.target.value)}>{(roles.data || []).map((r) => <option key={r.name}>{r.name}</option>)}</Select></Field>
        {!isOwner && <p className="text-xs text-muted-foreground">Only the owner can change who is owner, admin or developer.</p>}
        {isOwner && role !== user.role && <Button onClick={saveRole} loading={a.busy} disabled={role === "developer" && user.role !== "developer" && pw.length < 12}>Change role</Button>}
        {role === "developer" && user.role !== "developer" && <p className="text-xs">Promoting to developer needs a new password of 12+ characters in the box below.</p>}
      </div>
      {nonFloorRole && <div className="rounded-md border p-3 space-y-2"><div className="font-medium text-sm">Production participation</div>
        <p className="text-xs text-muted-foreground">Owners and developers normally stay out of production. Switch this on so this same account can also be assigned tasks, earn XP and appear in the team. No second account is needed.</p>
        {isOwner ? (user.works_on_floor ? <Button variant="outline" onClick={() => floor(false)} loading={a.busy}>Stop taking part in production</Button> : <Button onClick={() => floor(true)} loading={a.busy}>Take part in production</Button>) : <p className="text-xs">Only the owner can change this.</p>}</div>}
      {!nonFloorRole && <p className="text-xs text-muted-foreground">Admin and employee accounts always take part in production, so one account can be both Admin and Employee.</p>}
      {canWrite && <div className="space-y-2"><Field label="Set a temporary password"><Input type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <Button variant="outline" onClick={reset} disabled={pw.length < 8} loading={a.busy}>Reset password</Button></div>}
    </div>
  );
}
