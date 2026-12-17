import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { HelpCircle, PlayCircle, X } from "lucide-react";
import { Button, Dialog, DialogContent, Notice } from "@/components/ui";
import { ApiError } from "@/lib/api";
import { get } from "@/lib/api";

/** Contextual help: opens the relevant guide section in the Help Centre (not its home page). */
export function HelpButton({ guide }: { guide?: string }) {
  if (!guide) return null;
  return <Button asChild variant="outline" size="sm"><Link to={`/help?guide=${encodeURIComponent(guide)}`} aria-label="Help for this screen"><HelpCircle className="h-4 w-4" />Help</Link></Button>;
}

export function PageHeader({ title, sub, help, tutorial, children }: { title: string; sub?: string; help?: string; tutorial?: string; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div><h1 className="text-xl font-semibold tracking-tight">{title}</h1>{sub && <p className="text-sm text-muted-foreground">{sub}</p>}</div>
      <div className="flex flex-wrap items-center gap-2">{children}<HelpButton guide={help} />{tutorial && <TutorialReplay id={tutorial} />}</div>
    </div>
  );
}

export function ErrorNotice({ error }: { error: ApiError | string | null }) {
  if (!error) return null;
  const msg = typeof error === "string" ? error : error.message;
  const rid = typeof error === "string" ? null : error.requestId;
  return <Notice kind="error" title={typeof error !== "string" && error.status === 403 ? "Not permitted" : "Something went wrong"}>{msg}{rid && <span className="ml-1 font-mono text-xs">[request {rid}]</span>}</Notice>;
}

type Tour = { id: string; title: string; steps: { title: string; body: string }[] };
const seenKey = (id: string) => `tt.tutorial.${id}`;

/** First-time walkthrough: a dismissible banner (never a blocking overlay). Replayable from the Help Centre and the screen's header. */
export function TutorialBanner({ id }: { id: string }) {
  const [tour, setTour] = useState<Tour | null>(null);
  const [hidden, setHidden] = useState(() => !!localStorage.getItem(seenKey(id)));
  const [open, setOpen] = useState(false);
  useEffect(() => { if (!hidden) get<Tour>(`/help/tutorials/${id}`).then(setTour).catch(() => setTour(null)); }, [id, hidden]);
  if (hidden || !tour) return null;
  const dismiss = () => { localStorage.setItem(seenKey(id), "1"); setHidden(true); };
  return (
    <>
      <div className="mb-3 flex items-center gap-3 rounded-md border border-primary/40 bg-primary/5 p-3 text-sm" data-testid={`tutorial-${id}`}>
        <PlayCircle className="h-5 w-5 text-primary" /><span className="flex-1">First time here? <strong>{tour.title}</strong></span>
        <Button size="sm" onClick={() => setOpen(true)}>Show me</Button>
        <Button size="sm" variant="ghost" onClick={dismiss} aria-label="Dismiss tutorial"><X className="h-4 w-4" /></Button>
      </div>
      <TutorialDialog tour={tour} open={open} onClose={() => { setOpen(false); dismiss(); }} />
    </>
  );
}

export function TutorialReplay({ id }: { id: string }) {
  const [tour, setTour] = useState<Tour | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => { get<Tour>(`/help/tutorials/${id}`).then(setTour).catch(() => setTour(null)); }, [id]);
  if (!tour) return null;
  return <><Button variant="ghost" size="sm" onClick={() => setOpen(true)}><PlayCircle className="h-4 w-4" />Tutorial</Button><TutorialDialog tour={tour} open={open} onClose={() => setOpen(false)} /></>;
}

export function TutorialDialog({ tour, open, onClose }: { tour: Tour; open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  useEffect(() => { if (open) setI(0); }, [open]);
  const s = tour.steps[i];
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={tour.title} description={`Step ${i + 1} of ${tour.steps.length}`}>
        {s && <div className="space-y-2"><h3 className="font-medium">{s.title}</h3><p className="text-sm text-muted-foreground">{s.body}</p></div>}
        <div className="mt-4 flex justify-between">
          <Button variant="outline" disabled={i === 0} onClick={() => setI(i - 1)}>Back</Button>
          {i < tour.steps.length - 1 ? <Button onClick={() => setI(i + 1)}>Next</Button> : <Button onClick={onClose}>Done</Button>}
        </div>
      </DialogContent>
    </Dialog>
  );
}
