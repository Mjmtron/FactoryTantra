import { useState } from "react";
import { post, get, put } from "@/lib/api";
import { useAction, useLoad, useTheme } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Notice } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";

export default function Settings() {
  const { user, has, clearMustChange } = useAuth();
  const { dark, toggle } = useTheme();
  const [oldp, setOld] = useState(""); const [newp, setNew] = useState("");
  const a = useAction();
  const auto = useLoad(() => (has("tasks.auto_assign") || has("system.configure") ? get<any>("/settings/auto-assign").catch(() => null) : Promise.resolve(null)), []);
  const change = async (e: React.FormEvent) => { e.preventDefault(); const r = await a.run(async () => { await post("/auth/change-password", { old_password: oldp, new_password: newp }); return true; }, "Password changed."); if (r) { setOld(""); setNew(""); clearMustChange(); } };
  const toggleAuto = async () => { await a.run(() => put("/settings/auto-assign", { enabled: !auto.data.enabled }), "Setting saved."); auto.reload(); };
  return (
    <div className="max-w-2xl space-y-4"><PageHeader title="Settings" help="owner-settings" />
      <ErrorNotice error={a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <Card><CardHeader><CardTitle>Your account</CardTitle></CardHeader><CardContent className="space-y-1 text-sm"><p>{user?.full_name} · <Badge>{user?.role}</Badge></p><p className="text-muted-foreground">Username: {user?.username}</p></CardContent></Card>
      <Card><CardHeader><CardTitle>Appearance</CardTitle></CardHeader><CardContent><Button variant="outline" onClick={toggle}>Switch to {dark ? "light" : "dark"} theme</Button></CardContent></Card>
      <Card><CardHeader><CardTitle>Change password</CardTitle></CardHeader><CardContent><form onSubmit={change} className="space-y-3">
        <Field label="Current password"><Input type="password" autoComplete="current-password" required value={oldp} onChange={(e) => setOld(e.target.value)} /></Field>
        <Field label="New password" hint="At least 8 characters (12 with letters and digits for developers)."><Input type="password" autoComplete="new-password" required minLength={8} value={newp} onChange={(e) => setNew(e.target.value)} /></Field>
        <Button type="submit" loading={a.busy}>Change password</Button></form></CardContent></Card>
      {auto.data && <Card><CardHeader><CardTitle>Automatic task assignment</CardTitle></CardHeader><CardContent className="flex items-center gap-3 text-sm"><Badge tone={auto.data.enabled ? "good" : "neutral"}>{auto.data.enabled ? "on" : "off"}</Badge><Button variant="outline" size="sm" onClick={toggleAuto}>Turn {auto.data.enabled ? "off" : "on"}</Button></CardContent></Card>}
    </div>
  );
}
