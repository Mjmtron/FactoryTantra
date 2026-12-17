import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { useAuth } from "@/lib/auth";
import { Badge, Card, CardContent, CardHeader, CardTitle, Spinner } from "@/components/ui";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtNum, pct } from "@/lib/utils";

const Stat = ({ label, value, sub, tone }: { label: string; value: string | number; sub?: string; tone?: "good" | "warn" | "bad" }) => (
  <Card><CardContent className="p-4"><p className="text-xs uppercase tracking-wide text-muted-foreground">{label}</p>
    <p className={"mt-1 text-2xl font-semibold tabular-nums " + (tone === "bad" ? "text-destructive" : tone === "warn" ? "text-warning" : "")}>{value}</p>
    {sub && <p className="text-xs text-muted-foreground">{sub}</p>}</CardContent></Card>
);

export default function Dashboard() {
  const { has } = useAuth();
  const ov = useLoad(() => get("/owner/overview"), []);
  const bn = useLoad(() => get("/owner/bottlenecks"), []);
  const dl = useLoad(() => get("/owner/delivery"), []);
  const ut = useLoad(() => get("/owner/utilisation"), []);
  const iv = useLoad(() => get("/owner/inventory"), []);
  const fin = useLoad(() => (has("finance.read") ? get("/owner/finance/profitability") : Promise.resolve(null)), []);
  if (ov.loading) return <Spinner />;
  const o: any = ov.data || {};
  const procs: any[] = (bn.data as any)?.processes || [];
  const chart = procs.map((p) => ({ name: p.process, pending: p.pending_pieces }));
  const late: any[] = (dl.data as any)?.late_orders || [];
  const emps: any[] = (ut.data as any)?.employees || [];
  const macs: any[] = (ut.data as any)?.machines || [];
  const low: any[] = (iv.data as any)?.below_minimum || [];
  return (
    <div className="space-y-4">
      <PageHeader title="Dashboard" sub="Business overview from live production data" help="owner-dashboard" />
      <TutorialBanner id="first-login" />
      <ErrorNotice error={ov.error} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Open orders" value={fmtNum(o.orders?.open ?? o.open_orders ?? o.orders_open)} sub={o.orders ? JSON.stringify(o.orders).replace(/[{}"]/g, "").replace(/,/g, " · ") : undefined} />
        <Stat label="Orders on time" value={(dl.data as any)?.on_time_rate == null ? "no data yet" : pct((dl.data as any).on_time_rate, 0)} sub={`${(dl.data as any)?.orders_measured ?? 0} orders measured (180 days)`} />
        <Stat label="Delayed orders" value={late.length} tone={late.length ? "bad" : "good"} />
        <Stat label="Below minimum stock" value={low.length} tone={low.length ? "warn" : "good"} />
      </div>
      <Card>
        <CardHeader><CardTitle>Production bottlenecks: pending pieces by process</CardTitle></CardHeader>
        <CardContent>
          {chart.length ? (
            <div className="h-64" role="img" aria-label="Bar chart of pending pieces per production process">
              <ResponsiveContainer><BarChart data={chart}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="name" fontSize={11} /><YAxis fontSize={11} /><Tooltip /><Bar dataKey="pending" fill="hsl(38 92% 52%)" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer>
            </div>) : <p className="text-sm text-muted-foreground">No pending work.</p>}
          <div className="mt-3 grid gap-2 md:grid-cols-2">
            {procs.filter((p) => p.pending_pieces).slice(0, 6).map((p) => (
              <div key={p.process} className="flex items-center justify-between rounded border p-2 text-sm"><span>{p.process}</span>
                <span className="text-xs text-muted-foreground">{p.days_to_clear_backlog != null ? `${p.days_to_clear_backlog} days to clear` : p.confidence}</span></div>))}
          </div>
        </CardContent>
      </Card>
      <div className="grid gap-3 lg:grid-cols-2">
        <Card><CardHeader><CardTitle>Employee utilisation</CardTitle></CardHeader><CardContent>
          {emps.length ? <ul className="space-y-1 text-sm">{emps.slice(0, 8).map((e) => <li key={e.user_id ?? e.name} className="flex justify-between"><span>{e.name}</span><Badge>{e.utilisation_pct != null ? `${e.utilisation_pct}%` : "–"}</Badge></li>)}</ul>
            : <p className="text-sm text-muted-foreground">Not enough production history yet. This indicator appears after a few days of recorded output.</p>}</CardContent></Card>
        <Card><CardHeader><CardTitle>Machine utilisation</CardTitle></CardHeader><CardContent>
          {macs.length ? <ul className="space-y-1 text-sm">{macs.slice(0, 8).map((m) => <li key={m.machine_id ?? m.name} className="flex justify-between"><span>{m.name}</span><Badge>{m.utilisation_pct != null ? `${m.utilisation_pct}%` : "–"}</Badge></li>)}</ul>
            : <p className="text-sm text-muted-foreground">Not enough production history yet.</p>}</CardContent></Card>
      </div>
      {late.length > 0 && <Card><CardHeader><CardTitle>Late orders</CardTitle></CardHeader><CardContent><ul className="space-y-1 text-sm">{late.slice(0, 10).map((l, i) => <li key={i}>{l.order_number} <span className="text-muted-foreground">({l.days_late ?? "?"} days late)</span></li>)}</ul></CardContent></Card>}
      {fin.data && <Card><CardHeader><CardTitle>Profitability snapshot</CardTitle></CardHeader><CardContent><pre className="overflow-auto text-xs text-muted-foreground">{JSON.stringify(fin.data, null, 2).slice(0, 1200)}</pre></CardContent></Card>}
    </div>
  );
}
