import { useState } from "react";
import { get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, DialogContent, Field, Input, Notice, Select, Spinner, Tabs, Textarea } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtBytes, fmtDate, fmtDuration, fmtNum } from "@/lib/utils";

const sevTone: Record<string, any> = { critical: "bad", warning: "warn", info: "info", ok: "good" };

export default function Developer() {
  const { hasAny } = useAuth();
  const all = [
    { id: "overview", label: "Overview", p: ["dev.health"] }, { id: "errors", label: "Error Centre", p: ["dev.errors"] }, { id: "api", label: "API Explorer", p: ["dev.api"] },
    { id: "db", label: "Database", p: ["dev.database"] }, { id: "net", label: "Network", p: ["dev.network"] }, { id: "maint", label: "Maintenance", p: ["dev.maintenance", "dev.service"] }, { id: "ver", label: "Versions", p: ["dev.health"] },
  ].filter((t) => hasAny(...t.p));
  const [tab, setTab] = useState(all[0]?.id || "overview");
  return (
    <div className="space-y-4">
      <PageHeader title="Developer Console" sub="Technical diagnostics. Business data and finance are not available to this role." help="developer-console" tutorial="developer-first-look" />
      <TutorialBanner id="developer-first-look" />
      <Tabs tabs={all} value={tab} onChange={setTab} />
      {tab === "overview" && <Overview />}{tab === "errors" && <Errors />}{tab === "api" && <ApiExplorer />}{tab === "db" && <Database />}
      {tab === "net" && <Network />}{tab === "maint" && <Maintenance />}{tab === "ver" && <Versions />}
    </div>
  );
}

function Meter({ label, value, sub }: { label: string; value: number; sub?: string }) {
  const tone = value >= 90 ? "bg-destructive" : value >= 75 ? "bg-warning" : "bg-success";
  return <Card><CardContent className="p-4"><p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p><p className="text-2xl font-semibold tabular-nums">{value}%</p>
    <div className="mt-2 h-2 overflow-hidden rounded bg-muted" role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} aria-label={label}><div className={`h-full ${tone}`} style={{ width: `${value}%` }} /></div>{sub && <p className="mt-1 text-xs text-muted-foreground">{sub}</p>}</CardContent></Card>;
}

function Overview() {
  const h = useLoad(() => get<any>("/dev/health"), []);
  const d = useLoad(() => get<any>("/dev/diagnostics"), []);
  if (h.loading) return <Spinner />;
  const x = h.data;
  return (
    <div className="space-y-4">
      <ErrorNotice error={h.error || d.error} />
      {d.data && <Card><CardHeader><CardTitle>Emergency diagnostics</CardTitle><Badge tone={sevTone[d.data.overall]}>{d.data.overall}</Badge></CardHeader><CardContent className="space-y-2" data-testid="diagnostics">
        {d.data.findings.length === 0 && <p className="text-sm text-success">No problems found.</p>}
        {d.data.findings.map((f: any) => <Notice key={f.key} kind={f.severity === "critical" ? "error" : f.severity === "warning" ? "warning" : "info"} title={f.title}>{f.detail}{f.recommendation && <span className="mt-1 block text-foreground">What to do: {f.recommendation}</span>}</Notice>)}
        <Button size="sm" variant="outline" onClick={() => { h.reload(); d.reload(); }}>Re-check</Button></CardContent></Card>}
      {x && <>
        <div className="grid gap-3 sm:grid-cols-3"><Meter label="CPU" value={x.cpu_percent} sub={`${x.cpu_count} logical cores`} /><Meter label="Memory" value={x.ram.percent} sub={`${fmtBytes(x.ram.used_bytes)} of ${fmtBytes(x.ram.total_bytes)}`} /><Meter label="Disk" value={x.disk.percent} sub={`${fmtBytes(x.disk.free_bytes)} free`} /></div>
        <div className="grid gap-3 sm:grid-cols-4">
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Backend</p><Badge tone="good">{x.backend.status}</Badge><p className="text-xs text-muted-foreground">v{x.backend.version} · up {fmtDuration(x.backend.process_uptime_s)}</p></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">PostgreSQL</p><Badge tone={x.postgresql.status === "ok" ? "good" : "bad"}>{x.postgresql.status}</Badge><p className="text-xs text-muted-foreground">v{x.postgresql.version} · {x.postgresql.latency_ms} ms</p></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Server uptime</p><p className="text-lg font-semibold">{fmtDuration(x.server_uptime_s)}</p></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Last good health check</p><p className="text-sm">{fmtDate(x.last_successful_health_check, true)}</p></CardContent></Card>
        </div>
        <Card><CardHeader><CardTitle>Background tasks</CardTitle></CardHeader><CardContent><DataTable rows={x.background_tasks} empty="No background task has run since the server started (they run on their own schedule)."
          cols={[{ key: "name", label: "Task" }, { key: "state", label: "State", render: (t) => <Badge tone={t.state === "ok" ? "good" : "bad"}>{t.state}</Badge> }, { key: "runs", label: "Runs", num: true }, { key: "failures", label: "Failures", num: true }, { key: "last_ok", label: "Last OK", render: (t) => fmtDate(t.last_ok, true) }, { key: "last_error", label: "Last error" }]} /></CardContent></Card></>}
    </div>
  );
}

function Errors() {
  const [cat, setCat] = useState("");
  const [hours, setHours] = useState("168");
  const list = useLoad(() => get<any>("/dev/errors", { category: cat, hours }), [cat, hours]);
  const [sel, setSel] = useState<any | null>(null);
  const open = async (id: number) => setSel(await get(`/dev/errors/${id}`));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Category" value={cat} onChange={(e) => setCat(e.target.value)}><option value="">All categories</option>{["api", "database", "worker", "drawing_scan", "excel_import", "application"].map((c) => <option key={c}>{c}</option>)}</Select>
        <Select aria-label="Period" value={hours} onChange={(e) => setHours(e.target.value)}><option value="24">24 hours</option><option value="168">7 days</option><option value="720">30 days</option></Select>
        {list.data && Object.entries(list.data.last_24h_by_category).map(([k, v]) => <Badge key={k} tone="warn">{k}: {String(v)}</Badge>)}
      </div>
      <ErrorNotice error={list.error} />
      {list.loading ? <Spinner /> : <DataTable csv="errors" rows={list.data?.items || []} empty="No errors recorded in this period." onRow={(r) => open(r.id)}
        cols={[{ key: "at", label: "Time", render: (r) => fmtDate(r.at, true), value: (r) => r.at }, { key: "category", label: "Category", render: (r) => <Badge tone="warn">{r.category}</Badge> }, { key: "request_id", label: "Request ID" }, { key: "method", label: "Method" }, { key: "path", label: "Path" }, { key: "status_code", label: "Status", num: true }, { key: "message", label: "Message" }]} />}
      <Dialog open={!!sel} onOpenChange={(o) => !o && setSel(null)}><DialogContent title={`Error #${sel?.id}`} description={`${sel?.category} · request ${sel?.request_id || "–"}`} className="w-[min(96vw,900px)]">
        <p className="mb-2 text-sm">{sel?.exc_type}: {sel?.message}</p><p className="mb-1 text-xs text-muted-foreground">Safe diagnostic traceback (secrets and directories removed)</p>
        <pre className="max-h-96 overflow-auto rounded bg-muted p-3 text-xs">{sel?.traceback || "(none)"}</pre></DialogContent></Dialog>
    </div>
  );
}

function ApiExplorer() {
  const routes = useLoad(() => get<any[]>("/dev/routes"), []);
  const [path, setPath] = useState("/dev/versions");
  const [res, setRes] = useState<any | null>(null);
  const a = useAction();
  const probe = async (p = path) => { setPath(p); const r = await a.run(() => post("/dev/api-probe", { path: p })); if (r) setRes(r); };
  return (
    <div className="space-y-3">
      <Notice kind="info">The probe sends a GET request as <strong>you</strong>. Endpoints your role cannot use answer 403, exactly as they would for any app. POST/PUT/DELETE cannot be sent from here.</Notice>
      <form onSubmit={(e) => { e.preventDefault(); probe(); }} className="flex gap-2"><Input aria-label="Path to probe" value={path} onChange={(e) => setPath(e.target.value)} className="font-mono" /><Button type="submit" loading={a.busy}>Send GET</Button></form>
      <ErrorNotice error={a.error} />
      {res && <Card><CardHeader><CardTitle>Response</CardTitle><div className="flex gap-2"><Badge tone={res.status_code < 300 ? "good" : res.status_code < 500 ? "warn" : "bad"}>{res.status_code}</Badge><Badge>{res.elapsed_ms} ms</Badge><Badge>{fmtNum(res.bytes)} bytes</Badge></div></CardHeader>
        <CardContent>{res.diagnosis && <p className="mb-2 text-sm text-warning">{res.diagnosis}</p>}<pre className="max-h-80 overflow-auto rounded bg-muted p-3 text-xs">{res.body_preview}</pre></CardContent></Card>}
      <DataTable rows={routes.data || []} csv="routes" pageSize={25} cols={[{ key: "path", label: "Path" }, { key: "methods", label: "Methods", render: (r) => r.methods.join(" "), value: (r) => r.methods.join(" ") }, { key: "description", label: "Description" },
        { key: "probe", label: "", render: (r) => r.probeable && !r.path.includes("{") ? <Button size="sm" variant="outline" onClick={() => probe(r.path)}>Probe</Button> : null }]} />
    </div>
  );
}

function Database() {
  const d = useLoad(() => get<any>("/dev/database"), []);
  const i = useLoad(() => get<any>("/dev/database/integrity"), []);
  if (d.loading) return <Spinner />;
  const x = d.data;
  return (
    <div className="space-y-4"><ErrorNotice error={d.error} />
      {x && <>
        <div className="grid gap-3 sm:grid-cols-4">
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Connection</p><Badge tone={x.connection.status === "ok" ? "good" : "bad"}>{x.connection.status}</Badge></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Size</p><p className="text-lg font-semibold">{fmtBytes(x.database_size_bytes)}</p></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Schema version</p><p className="text-lg font-semibold">{x.migration.current}</p><Badge tone={x.migration.up_to_date ? "good" : "bad"}>{x.migration.up_to_date ? "up to date" : "behind"}</Badge></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Last valid backup</p><p className="text-sm">{x.backup.last_valid ? fmtDate(x.backup.last_valid.created, true) : "none"}</p></CardContent></Card>
        </div>
        <Card><CardHeader><CardTitle>Integrity checks (read-only)</CardTitle><Button size="sm" variant="outline" onClick={i.reload}>Run again</Button></CardHeader><CardContent>
          {i.data?.checks.map((c: any) => <p key={c.check} className="text-sm"><Badge tone={c.ok ? "good" : "bad"}>{c.ok ? "pass" : "FAIL"}</Badge> {c.check} <span className="text-muted-foreground">{c.detail}</span></p>)}</CardContent></Card>
        <Card><CardHeader><CardTitle>Tables ({x.table_count})</CardTitle></CardHeader><CardContent><DataTable csv="tables" rows={x.tables} pageSize={20} rowKey={(r) => r.table} cols={[{ key: "table", label: "Table" }, { key: "rows", label: "Rows", num: true }, { key: "size_bytes", label: "Size", num: true, render: (r) => fmtBytes(r.size_bytes) }]} /></CardContent></Card>
        <Card><CardHeader><CardTitle>Migration history</CardTitle></CardHeader><CardContent><DataTable rows={x.migration.history} pageSize={10} rowKey={(r) => r.revision} cols={[{ key: "revision", label: "Revision" }, { key: "description", label: "Description" }]} /></CardContent></Card></>}
    </div>
  );
}

function Network() {
  const n = useLoad(() => get<any>("/dev/network"), []);
  if (n.loading) return <Spinner />;
  const x = n.data, t = x?.tailscale;
  return (
    <div className="space-y-4"><ErrorNotice error={n.error} />
      {x && <>
        <Card><CardHeader><CardTitle>Tailscale</CardTitle><Badge tone={t.state === "connected" ? "good" : t.state === "unknown" ? "neutral" : "warn"}>{t.state}</Badge></CardHeader><CardContent className="space-y-1 text-sm">
          {t.detail && <p className="text-muted-foreground">{t.detail}</p>}
          {t.tailscale_ips && <p>Server Tailscale IP: <span className="font-mono">{t.tailscale_ips.join(", ")}</span></p>}{t.magicdns_name && <p>MagicDNS name: <span className="font-mono">{t.magicdns_name}</span></p>}
          {t.peers?.length > 0 && <DataTable rows={t.peers} rowKey={(r) => r.host} cols={[{ key: "host", label: "Device" }, { key: "os", label: "OS" }, { key: "online", label: "Online", render: (r) => <Badge tone={r.online ? "good" : "neutral"}>{r.online ? "online" : "offline"}</Badge> }, { key: "last_seen", label: "Last seen", render: (r) => fmtDate(r.last_seen, true) }]} />}</CardContent></Card>
        <div className="grid gap-3 sm:grid-cols-3"><Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Backend reachable</p><Badge tone="good">yes</Badge><p className="text-xs text-muted-foreground">{x.backend.note}</p></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">API</p><Badge tone="good">{x.api.status}</Badge></CardContent></Card>
          <Card><CardContent className="p-4"><p className="text-xs text-muted-foreground">Last successful login</p><p className="text-sm">{fmtDate(x.last_successful_login, true)}</p><p className="text-xs text-muted-foreground">{x.last_successful_login_note}</p></CardContent></Card></div>
        <Notice kind="info">{x.authorization_note}</Notice></>}
    </div>
  );
}

function Maintenance() {
  const { has } = useAuth();
  const backups = useLoad(() => (has("dev.maintenance") ? get<any>("/dev/maintenance/backups") : Promise.resolve(null)), []);
  const scanner = useLoad(() => (has("dev.maintenance") ? get<any>("/dev/maintenance/drawing-scanner") : Promise.resolve(null)), []);
  const [logs, setLogs] = useState<string[] | null>(null);
  const [confirm, setConfirm] = useState<"backup" | "restart" | null>(null);
  const [reason, setReason] = useState("");
  const [word, setWord] = useState("");
  const a = useAction();
  const logsLoad = async () => { const r = await a.run(() => get<any>("/dev/maintenance/logs", { lines: 200 })); if (r) setLogs(r.lines); };
  const run = async () => {
    const body = confirm === "backup" ? { confirm: "BACKUP", reason } : { confirm: "RESTART", reason };
    const r = await a.run(() => post(confirm === "backup" ? "/dev/maintenance/backup" : "/dev/maintenance/restart-service", body), confirm === "backup" ? "Backup created and verified." : "Restart requested.");
    if (r) { setConfirm(null); setWord(""); setReason(""); backups.reload(); }
  };
  const need = confirm === "backup" ? "BACKUP" : "RESTART";
  return (
    <div className="space-y-4">
      <ErrorNotice error={a.error} />{a.ok && <Notice kind="success">{a.ok}</Notice>}
      <Card><CardHeader><CardTitle>Safe checks</CardTitle></CardHeader><CardContent className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => a.run(() => post("/dev/maintenance/health-check"), "Health check done: see Overview.")}>Run health check</Button>
        <Button variant="outline" onClick={() => a.run(() => post("/dev/maintenance/integrity-check"), "Integrity check done: see Database.")}>Run integrity check</Button>
        <Button variant="outline" onClick={logsLoad}>View service log</Button></CardContent></Card>
      <Card><CardHeader><CardTitle>Controlled operations (confirmation + audit log)</CardTitle></CardHeader><CardContent className="space-y-2">
        <div className="flex flex-wrap gap-2">{has("dev.maintenance") && <Button onClick={() => setConfirm("backup")}>Trigger backup</Button>}{has("dev.service") && <Button variant="destructive" onClick={() => setConfirm("restart")}>Restart backend service</Button>}</div>
        {backups.data && <p className="text-xs text-muted-foreground">{backups.data.restore}</p>}</CardContent></Card>
      {backups.data && <Card><CardHeader><CardTitle>Backup history</CardTitle></CardHeader><CardContent>{backups.data.warnings.map((w: string) => <Notice key={w} kind="warning">{w}</Notice>)}
        <DataTable rows={backups.data.backups} empty="No backups yet." rowKey={(r) => r.name + r.location} cols={[{ key: "name", label: "Backup" }, { key: "created", label: "Created", render: (r) => fmtDate(r.created, true) }, { key: "bytes", label: "Size", num: true, render: (r) => fmtBytes(r.bytes) }, { key: "ok", label: "Verified", render: (r) => <Badge tone={r.ok ? "good" : "bad"}>{r.ok ? "ok" : "problem"}</Badge> }, { key: "location", label: "Where" }]} /></CardContent></Card>}
      {scanner.data && <Card><CardHeader><CardTitle>Drawing scanner</CardTitle></CardHeader><CardContent className="space-y-1 text-sm"><p>Runs every {scanner.data.interval_minutes} minutes. Task: {scanner.data.task ? <Badge tone={scanner.data.task.state === "ok" ? "good" : "bad"}>{scanner.data.task.state}</Badge> : "not run yet since server start"}</p>
        <p className="text-xs text-muted-foreground">Files by status: {JSON.stringify(scanner.data.files_by_status)}</p></CardContent></Card>}
      {logs && <Card><CardHeader><CardTitle>Service log (redacted)</CardTitle></CardHeader><CardContent><pre className="max-h-96 overflow-auto rounded bg-muted p-3 text-xs">{logs.join("\n") || "(log is empty)"}</pre></CardContent></Card>}
      <Dialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}><DialogContent title={confirm === "backup" ? "Trigger a backup" : "Restart the backend service"} description="This is recorded in the audit log.">
        <div className="space-y-3"><Field label="Reason"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why are you doing this?" /></Field>
          <Field label={`Type ${need} to confirm`}><Input value={word} onChange={(e) => setWord(e.target.value)} /></Field>
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setConfirm(null)}>Cancel</Button><Button variant={confirm === "restart" ? "destructive" : "default"} disabled={word !== need || reason.trim().length < 5} loading={a.busy} onClick={run}>Confirm</Button></div></div></DialogContent></Dialog>
    </div>
  );
}

function Versions() {
  const v = useLoad(() => get<any>("/dev/versions"), []);
  const u = useLoad(() => get<any>("/dev/maintenance/updates").catch(() => null), []);
  if (v.loading) return <Spinner />;
  const x = v.data;
  const rows = x ? [["Release", x.release], ["Backend", x.backend], ["Upgraded from", x.upgraded_from], ["Desktop frontend", x.desktop_frontend.version || "not installed"], ["Database schema", `${x.database_migration.current} (head ${x.database_migration.head})`],
    ["Installation version", x.installation.version], ["Installed", fmtDate(x.installation.installed_at, true)], ["Last upgrade", x.installation.last_upgrade_at ? `${fmtDate(x.installation.last_upgrade_at, true)} (from ${x.installation.previous_version})` : "none recorded"]] : [];
  return (
    <div className="space-y-3"><ErrorNotice error={v.error} />
      <Card><CardContent className="p-4"><dl className="grid grid-cols-[180px_1fr] gap-y-2 text-sm">{rows.map(([k, val]) => <><dt className="text-muted-foreground" key={"k" + k}>{k}</dt><dd key={"v" + k}>{String(val)}</dd></>)}</dl></CardContent></Card>
      <Card><CardHeader><CardTitle>Mobile and desktop clients seen since the server started</CardTitle></CardHeader><CardContent>
        {Object.keys(x?.android_clients_seen_since_server_start || {}).length ? <ul className="text-sm">{Object.entries<any>(x.android_clients_seen_since_server_start).map(([k, c]) => <li key={k}>{k}: v{c.version} <span className="text-muted-foreground">(last seen {fmtDate(c.last_seen, true)})</span></li>)}</ul> : <p className="text-sm text-muted-foreground">No client has reported a version yet.</p>}</CardContent></Card>
      {u.data && <Notice kind="info" title="Software updates">{u.data.note}</Notice>}
    </div>
  );
}
