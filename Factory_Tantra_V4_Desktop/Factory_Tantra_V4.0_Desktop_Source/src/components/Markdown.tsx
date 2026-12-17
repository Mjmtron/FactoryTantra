import { Fragment, type ReactNode } from "react";

/** Minimal, safe Markdown subset for help content: paragraphs, - lists, 1. lists, **bold**, `code`, > notes, ### headings.
 *  Content is rendered as React nodes (never innerHTML), so help text can never inject markup. */
function inline(s: string): ReactNode[] {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((p, i) =>
    p.startsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : p.startsWith("`") ? <code key={i} className="rounded bg-muted px-1 font-mono text-xs">{p.slice(1, -1)}</code> : <Fragment key={i}>{p}</Fragment>);
}
export function Markdown({ text }: { text: string }) {
  const lines = (text || "").split("\n");
  const out: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (/^\s*[-*] /.test(l)) { const items: string[] = []; while (i < lines.length && /^\s*[-*] /.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*] /, "")); out.push(<ul key={out.length} className="ml-5 list-disc space-y-1">{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ul>); continue; }
    if (/^\s*\d+\. /.test(l)) { const items: string[] = []; while (i < lines.length && /^\s*\d+\. /.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+\. /, "")); out.push(<ol key={out.length} className="ml-5 list-decimal space-y-1">{items.map((t, k) => <li key={k}>{inline(t)}</li>)}</ol>); continue; }
    if (l.startsWith("> ")) { const b: string[] = []; while (i < lines.length && lines[i].startsWith("> ")) b.push(lines[i++].slice(2)); out.push(<blockquote key={out.length} className="rounded border-l-4 border-primary bg-primary/5 p-2 text-sm">{inline(b.join(" "))}</blockquote>); continue; }
    if (l.startsWith("### ")) { out.push(<h4 key={out.length} className="font-semibold">{inline(l.slice(4))}</h4>); i++; continue; }
    const p: string[] = []; while (i < lines.length && lines[i].trim() && !/^\s*([-*]|\d+\.) /.test(lines[i]) && !lines[i].startsWith("> ") && !lines[i].startsWith("### ")) p.push(lines[i++]);
    out.push(<p key={out.length}>{inline(p.join(" "))}</p>);
  }
  return <div className="space-y-2 text-sm leading-relaxed">{out}</div>;
}
