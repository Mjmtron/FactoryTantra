import { useState } from "react";
import { api, download, get, post } from "@/lib/api";
import { useAction, useLoad } from "@/lib/hooks";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Field, Input, Notice, Select } from "@/components/ui";
import { DataTable } from "@/components/DataTable";
import { ErrorNotice, PageHeader, TutorialBanner } from "@/components/Page";
import { fmtDate } from "@/lib/utils";

type Insp = any;
const catTone: Record<string, any> = { new: "good", update: "info", unchanged: "neutral", error: "bad", duplicate: "warn", conflict: "warn" };

export default function ExcelImport() {
  const companies = useLoad(() => get<any[]>("/companies"), []);
  const history = useLoad(() => get<any[]>("/excel/sessions"), []);
  const [file, setFile] = useState<File | null>(null);
  const [insp, setInsp] = useState<Insp | null>(null);
  const [sess, setSess] = useState<any | null>(null);
  const [company, setCompany] = useState("");
  const [orderNo, setOrderNo] = useState("");
  const [bend, setBend] = useState("");
  const [dec, setDec] = useState<Record<number, string>>({});
  const a = useAction();

  const inspect = async (f: File) => {
    setFile(f); setSess(null); setInsp(null);
    const fd = new FormData(); fd.append("file", f);
    const r = await a.run(() => api("/excel/inspect", { method: "POST", form: fd }));
    if (r) { setInsp(r); setOrderNo(r.suggested_order_number || ""); setBend(r.bending?.column || ""); }
  };
  const preview = async () => {
    if (!file || !insp) return;
    const mapping = { ...insp.suggested_mapping, ...(bend ? { bending: bend } : {}) };
    const fd = new FormData();
    fd.append("file", file); fd.append("mapping", JSON.stringify(mapping));
    if (company) fd.append("company_id", company);
    if (orderNo) fd.append("order_number", orderNo);
    const r = await a.run(() => api("/excel/preview", { method: "POST", form: fd }));
    if (r) { setSess(r); setDec({}); }
  };
  const pending = (sess?.changes || []).filter((c: any) => c.needs_decision && !dec[c.id] && (!c.resolution || c.resolution === "pending"));
  const errors = (sess?.changes || []).filter((c: any) => c.errors?.length);
  const approve = async () => {
    const decisions = Object.entries(dec).map(([id, resolution]) => ({ change_id: Number(id), resolution }));
    const r = await a.run(() => post(`/excel/sessions/${sess.id}/approve`, { decisions }), "Import committed. Nothing was written before this step.");
    if (r) { setSess(r); history.reload(); }
  };
  const reject = async () => { const r = await a.run(() => post(`/excel/sessions/${sess.id}/reject`, { note: "Rejected in preview" }), "Import rejected. No order was changed."); if (r) { setSess(null); history.reload(); } };

  return (
    <div className="space-y-4">
      <PageHeader title="Excel Import" sub="Upload, preview and validate before anything is written" help="admin-excel-import" tutorial="first-excel-import">
        <Button variant="outline" onClick={() => download("/excel/template", "factory_tantra_order_template.xlsx")}>Download template</Button>
      </PageHeader>
      <TutorialBanner id="first-excel-import" />
      <ErrorNotice error={a.error} />
      {a.ok && <Notice kind="success">{a.ok}</Notice>}
      <Card><CardHeader><CardTitle>1. Choose a file</CardTitle></CardHeader><CardContent className="space-y-3">
        <Input type="file" accept=".xlsx,.xls,.csv" aria-label="Excel file" onChange={(e) => e.target.files?.[0] && inspect(e.target.files[0])} />
        {insp && <>
          <p className="text-sm text-muted-foreground">{insp.rows} rows read from {file?.name}. Identity column: <strong>{insp.identity}</strong>.</p>
          {insp.unmapped_required?.length > 0 && <Notice kind="warning" title="Some required columns were not recognised">{insp.unmapped_required.join(", ")}: the preview will list these rows as errors.</Notice>}
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Company"><Select value={company} onChange={(e) => setCompany(e.target.value)} className="w-full"><option value="">Existing order / from sheet</option>{(companies.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
            <Field label="Order number"><Input value={orderNo} onChange={(e) => setOrderNo(e.target.value)} /></Field>
            <Field label="Bending column" hint={insp.bending?.needs_choice ? "Several columns look like bending: pick the right one." : "Detected automatically."}>
              <Select value={bend} onChange={(e) => setBend(e.target.value)} className="w-full"><option value="">None</option>{(insp.bending?.candidates || []).map((c: any) => <option key={c.header} value={c.header}>{c.header} (e.g. {String(c.sample).slice(0, 18)})</option>)}</Select></Field>
          </div>
          <Button onClick={preview} loading={a.busy}>Preview changes</Button></>}
      </CardContent></Card>

      {sess && <Card><CardHeader><CardTitle>2. Review: session {sess.id} · {sess.status}</CardTitle></CardHeader><CardContent className="space-y-3">
        <div className="flex flex-wrap gap-2 text-sm">{Object.entries(sess.summary || {}).filter(([, v]) => typeof v === "number").map(([k, v]) => <Badge key={k}>{k}: {String(v)}</Badge>)}</div>
        {errors.length > 0 && <Notice kind="error" title={`${errors.length} row(s) have errors: nothing can be imported yet`}>An import is all-or-nothing. Fix the rows marked <strong>error</strong> in the spreadsheet, then choose the corrected file again and preview. You can also reject this preview; no order has been changed.</Notice>}
        <DataTable csv={`import-${sess.id}`} rows={sess.changes || []} pageSize={25}
          cols={[{ key: "row", label: "Row", num: true }, { key: "category", label: "Change", render: (c) => <Badge tone={catTone[c.category] || "neutral"}>{c.category}</Badge> },
            { key: "name", label: "Part", render: (c) => <span>{c.name || c.part_number}</span> }, { key: "part_number", label: "Part no." },
            { key: "bending", label: "Bending", render: (c) => c.bending ? <span title={`Excel: ${c.bending.excel_value}`}>{c.bending.status}</span> : "–", value: (c) => c.bending?.status },
            { key: "diffs", label: "Details", render: (c) => <span className="text-xs">{(c.errors || []).join("; ") || (c.warnings || []).join("; ") || (Array.isArray(c.diffs) ? c.diffs.map((d: any) => d.field || d).join(", ") : "")}</span>, value: (c) => (c.errors || []).join(" ") },
            { key: "resolution", label: "Decision", render: (c) => c.needs_decision && sess.status === "previewed" ? (
              <Select aria-label={`Decision for row ${c.row}`} value={dec[c.id] || ""} onChange={(e) => setDec({ ...dec, [c.id]: e.target.value })}><option value="">Choose…</option>{(c.options || []).map((o: string) => <option key={o}>{o}</option>)}</Select>) : <span className="text-xs text-muted-foreground">{c.resolution}</span>, value: (c) => c.resolution }]} />
        {sess.status === "previewed" && <div className="flex items-center gap-2">
          <Button onClick={approve} loading={a.busy} disabled={pending.length > 0 || errors.length > 0}>Commit import</Button><Button variant="outline" onClick={reject}>Reject</Button>
          {errors.length > 0 && <span className="text-xs text-destructive">Fix the errors first</span>}{pending.length > 0 && <span className="text-xs text-warning">{pending.length} row(s) still need a decision</span>}</div>}
      </CardContent></Card>}

      <Card><CardHeader><CardTitle>Import history</CardTitle></CardHeader><CardContent>
        <DataTable csv="import-history" rows={history.data || []} empty="No imports yet."
          cols={[{ key: "id", label: "#", num: true }, { key: "filename", label: "File" }, { key: "order_number", label: "Order" }, { key: "revision_no", label: "Rev", num: true },
            { key: "status", label: "Status", render: (r) => <Badge tone={r.status === "applied" ? "good" : r.status === "rejected" ? "bad" : "warn"}>{r.status}</Badge> }, { key: "created_at", label: "When", render: (r) => fmtDate(r.created_at, true) }]} />
      </CardContent></Card>
    </div>
  );
}
