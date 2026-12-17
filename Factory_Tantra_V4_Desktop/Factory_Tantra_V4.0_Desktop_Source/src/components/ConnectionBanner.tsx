import { useEffect, useRef, useState } from "react";
import { WifiOff } from "lucide-react";

/** v4.3 server-outage handling for the desktop app. While the page is open it checks GET /health every 8 s (3 s when the server is
 *  already known to be down). When the server stops answering a banner says so and the app keeps retrying by itself; the moment the
 *  server is back the page reloads once, which signs in again from the HttpOnly session cookie, so nobody has to touch anything. */
export function ConnectionBanner() {
  const [down, setDown] = useState(false);
  const [since, setSince] = useState<number | null>(null);
  const [tries, setTries] = useState(0);
  const wasDown = useRef(false);
  useEffect(() => {
    let stop = false; let timer: ReturnType<typeof setTimeout>;
    const check = async () => {
      let ok = false;
      try { const c = new AbortController(); const t = setTimeout(() => c.abort(), 4000); const r = await fetch("/health", { cache: "no-store", signal: c.signal }); clearTimeout(t); ok = r.ok; } catch { ok = false; }
      if (stop) return;
      if (ok) {
        if (wasDown.current) { window.location.reload(); return; }
        setDown(false);
      } else {
        if (!wasDown.current) setSince(Date.now());
        wasDown.current = true; setDown(true); setTries((n) => n + 1);
      }
      timer = setTimeout(check, wasDown.current ? 3000 : 8000);
    };
    timer = setTimeout(check, 8000);
    const onOnline = () => { clearTimeout(timer); check(); };
    window.addEventListener("online", onOnline);
    return () => { stop = true; clearTimeout(timer); window.removeEventListener("online", onOnline); };
  }, []);
  if (!down) return null;
  const secs = since ? Math.round((Date.now() - since) / 1000) : 0;
  return (
    <div role="alert" aria-live="assertive" className="flex items-center gap-2 bg-destructive px-4 py-2 text-sm font-medium text-destructive-foreground">
      <WifiOff className="h-4 w-4" aria-hidden />
      The server is not reachable (checked {tries} time{tries === 1 ? "" : "s"}{secs ? `, down for about ${secs} s` : ""}). Your screen will come back by itself as soon as it answers. Nothing you already saved is lost.
    </div>
  );
}
