import { useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Button, Card, CardContent, Field, Input, Notice } from "@/components/ui";
import { ApiError } from "@/lib/api";

export default function Login() {
  const { user, login, loading } = useAuth();
  const [u, setU] = useState(""); const [p, setP] = useState("");
  const [err, setErr] = useState<string | null>(null); const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(null);
    try { await login(u.trim(), p); } catch (x) { setErr(x instanceof ApiError ? x.message : "Sign-in failed"); } finally { setBusy(false); }
  };
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <Card className="w-full max-w-sm">
        <CardContent className="space-y-4 p-6">
          <div className="flex items-center gap-2"><div className="grid h-9 w-9 place-items-center rounded bg-primary text-lg font-black text-primary-foreground">T</div><div><h1 className="text-lg font-semibold">Factory Tantra</h1><p className="text-xs text-muted-foreground">Sign in to continue</p></div></div>
          {err && <Notice kind="error">{err}</Notice>}
          <form onSubmit={submit} className="space-y-3">
            <Field label="Username"><Input autoFocus autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} required /></Field>
            <Field label="Password"><Input type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} required /></Field>
            <Button type="submit" className="w-full" loading={busy || loading}>Sign in</Button>
          </form>
          <p className="text-xs text-muted-foreground">Access needs both a private-network connection and your Factory Tantra login.</p>
        </CardContent>
      </Card>
    </div>
  );
}
