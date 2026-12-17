import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { get } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { Badge, Button, Card, CardContent, Input, Notice, Select, Spinner } from "@/components/ui";
import { Markdown } from "@/components/Markdown";
import { ErrorNotice, PageHeader, TutorialDialog } from "@/components/Page";

type Guide = { id: string; title: string; description: string; roles: string[]; module: string; version: string; tags: string[]; steps?: { title: string; body: string; illustration?: string }[]; related?: string[]; tutorial?: string | null };

/** Help Centre. Content comes from the server's shared help library (the same JSON the Android app reads). */
export default function Help() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const list = useLoad(() => get<Guide[]>("/help/guides", { q, role }), [q, role]);
  const tours = useLoad(() => get<any[]>("/help/tutorials"), []);
  const sel = params.get("guide") || "";
  const guide = useLoad(() => (sel ? get<Guide>(`/help/guides/${sel}`) : Promise.resolve(null)), [sel]);
  const [tour, setTour] = useState<any | null>(null);
  useEffect(() => { if (!sel && list.data?.length && !q && !role) { /* keep the list view */ } }, [sel, list.data, q, role]);
  const groups = useMemo(() => { const g: Record<string, Guide[]> = {}; (list.data || []).forEach((x) => { (g[x.roles[0] || "all"] ||= []).push(x); }); return g; }, [list.data]);
  const open = (id: string) => setParams({ guide: id });
  const replay = async (id: string) => setTour(await get(`/help/tutorials/${id}`));
  return (
    <div>
      <PageHeader title="Help Centre" sub="Guides for owners, administrators, employees and developers" />
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <aside className="space-y-3">
          <Input type="search" aria-label="Search help" placeholder="Search: feature, problem, error message…" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select aria-label="Filter by role" value={role} onChange={(e) => setRole(e.target.value)} className="w-full"><option value="">All roles</option><option value="owner">Owner</option><option value="admin">Admin</option><option value="employee">Employee</option><option value="developer">Developer</option></Select>
          <ErrorNotice error={list.error} />
          {list.loading ? <Spinner /> : Object.entries(groups).map(([r, gs]) => (
            <div key={r}><h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{r} guides</h2>
              <ul className="space-y-1">{gs.map((g) => <li key={g.id}><button onClick={() => open(g.id)} className={"w-full rounded-md px-3 py-2 text-left text-sm hover:bg-accent " + (sel === g.id ? "bg-primary/15 font-medium" : "")}>{g.title}</button></li>)}</ul></div>))}
          {!list.loading && !(list.data || []).length && <p className="text-sm text-muted-foreground">No guide matches your search.</p>}
          {(tours.data || []).length > 0 && <div><h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Walkthroughs</h2>
            <ul className="space-y-1">{tours.data!.map((t) => <li key={t.id}><Button variant="outline" size="sm" className="w-full justify-start" onClick={() => replay(t.id)}>Replay: {t.title}</Button></li>)}</ul></div>}
        </aside>
        <section aria-live="polite">
          {!sel ? <Notice kind="info" title="Choose a guide">Pick a guide on the left, or search by feature, role, common problem or error message. Every screen also has a Help button that opens the guide for that screen.</Notice>
            : guide.loading ? <Spinner /> : guide.error ? <ErrorNotice error={guide.error} /> : guide.data && (
              <Card><CardContent className="space-y-4 p-6">
                <div><h1 className="text-xl font-semibold">{guide.data.title}</h1><p className="text-sm text-muted-foreground">{guide.data.description}</p>
                  <div className="mt-2 flex flex-wrap gap-1">{guide.data.roles.map((r) => <Badge key={r} tone="info">{r}</Badge>)}<Badge>{guide.data.module}</Badge><Badge>updated v{guide.data.version}</Badge></div></div>
                <ol className="space-y-4">{(guide.data.steps || []).map((s, i) => (
                  <li key={i} className="rounded-md border p-4"><h2 className="mb-1 font-medium"><span className="mr-2 text-primary">{i + 1}.</span>{s.title}</h2><Markdown text={s.body} /></li>))}</ol>
                {guide.data.tutorial && <Button variant="outline" onClick={() => replay(guide.data!.tutorial!)}>Start the walkthrough</Button>}
                {(guide.data.related || []).length > 0 && <div><h2 className="mb-1 text-sm font-medium">Related guides</h2><ul className="flex flex-wrap gap-2">{guide.data.related!.map((r) => <li key={r}><Button asChild variant="outline" size="sm"><Link to={`/help?guide=${r}`}>{r.replace(/-/g, " ")}</Link></Button></li>)}</ul></div>}
              </CardContent></Card>)}
        </section>
      </div>
      {tour && <TutorialDialog tour={tour} open onClose={() => setTour(null)} />}
    </div>
  );
}
