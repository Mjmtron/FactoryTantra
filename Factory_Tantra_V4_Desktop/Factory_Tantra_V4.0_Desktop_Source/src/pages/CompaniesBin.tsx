import { useState } from "react";
import { get, post, patch, del } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import { Button, Input } from "@/components/ui";
import { ErrorNotice, PageHeader } from "@/components/Page";

export default function CompaniesBin() {
  const companies = useLoad(() => get<any[]>("/companies"), []);
  const bin = useLoad(() => get<any[]>("/orders", { status: "removed", archived: "all" }), []);
  const [name, setName] = useState("");
  const [q, setQ] = useState("");
  const [error, setError] = useState<string | null>(null);
  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); companies.reload(); bin.reload(); } catch (e: any) { setError(e.message); }
  };
  const rows = (companies.data || []).filter((c) => c.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-4">
      <PageHeader title="Companies & Order Bin" sub="Manage company names and restore removed orders" />
      <ErrorNotice error={error || companies.error || bin.error} />
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); act(async () => { await post("/companies", { name }); setName(""); }); }}>
        <Input required placeholder="New company name" value={name} onChange={(e) => setName(e.target.value)} />
        <Button type="submit">Add company</Button>
      </form>
      <Input placeholder="Search companies" value={q} onChange={(e) => setQ(e.target.value)} />
      {rows.map((c) => (
        <div key={c.id} className="flex items-center gap-2 border-b py-1">
          <span className="flex-1">{c.name}{!c.is_active && " (archived)"}</span>
          <Button variant="outline" onClick={() => { const n = window.prompt("Company name", c.name); if (n) act(() => patch(`/companies/${c.id}`, { name: n })); }}>Rename</Button>
          <Button variant="outline" onClick={() => { if (!c.is_active) act(() => patch(`/companies/${c.id}`, { is_active: true })); else if (window.confirm(`Remove ${c.name}?`)) act(() => del(`/companies/${c.id}`)); }}>{c.is_active ? "Remove" : "Restore"}</Button>
        </div>
      ))}
      <h2 className="text-lg font-semibold">Order bin</h2>
      {bin.data?.length === 0 && <p className="text-muted-foreground">The bin is empty.</p>}
      {(bin.data || []).map((o) => (
        <div key={o.id} className="flex items-center gap-2 border-b py-1">
          <span className="flex-1">{o.order_number.split("~removed-")[0]} · {o.company}</span>
          <Button variant="outline" onClick={() => act(() => post(`/orders/${o.id}/restore`))}>Restore</Button>
        </div>
      ))}
    </div>
  );
}
