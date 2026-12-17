import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { LogOut, Moon, Sun, Menu, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { visibleNav } from "@/lib/nav";
import { useTheme } from "@/lib/hooks";
import { Button } from "@/components/ui";
import { cn } from "@/lib/utils";
import { CLIENT_VERSION } from "@/lib/api";
import { ConnectionBanner } from "@/components/ConnectionBanner";

export function Layout() {
  const { user, logout, mode, mustChangePassword } = useAuth();
  const nav = visibleNav(user?.permissions || [], mode);
  const { dark, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const go = useNavigate();
  const modeLabel = { management: "Management", employee: "Employee", developer: "Developer", none: "" }[mode];
  return (
    <div className="flex min-h-screen">
      <aside className={cn("fixed inset-y-0 left-0 z-30 w-60 shrink-0 overflow-y-auto border-r bg-card transition-transform md:static md:translate-x-0", open ? "translate-x-0" : "-translate-x-full")} aria-label="Main navigation">
        <div className="flex h-14 items-center gap-2 border-b px-4"><div className="grid h-7 w-7 place-items-center rounded bg-primary font-black text-primary-foreground">T</div><span className="font-semibold tracking-wide">Factory Tantra</span></div>
        <nav className="space-y-0.5 p-2">
          {nav.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={() => setOpen(false)}
              className={({ isActive }) => cn("flex items-center gap-3 rounded-md px-3 py-2 text-sm", isActive ? "bg-primary/15 font-medium text-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground")}>
              <n.icon className="h-4 w-4" />{n.label}
            </NavLink>))}
        </nav>
        <div className="mt-2 border-t p-3 text-xs text-muted-foreground">Desktop v{CLIENT_VERSION}</div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b bg-card px-4">
          <Button variant="ghost" size="icon" className="md:hidden" onClick={() => setOpen((o) => !o)} aria-label="Toggle navigation"><Menu className="h-5 w-5" /></Button>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">{modeLabel} mode</span>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden text-sm sm:inline" data-testid="whoami">{user?.full_name} <span className="text-muted-foreground">· {user?.role}</span></span>
            <Button variant="ghost" size="icon" onClick={toggle} aria-label="Toggle light or dark theme">{dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}</Button>
            <Button variant="outline" size="sm" onClick={async () => { await logout(); go("/login"); }}><LogOut className="h-4 w-4" />Sign out</Button>
          </div>
        </header>
        <ConnectionBanner />
        <main className="flex-1 p-4 md:p-6" id="main">
          {mustChangePassword && <div role="alert" className="mb-4 rounded-md border border-warning/50 bg-warning/10 p-3 text-sm">You are using a temporary password. <NavLink to="/settings" className="font-medium underline">Choose a new password now</NavLink>.</div>}
          <Outlet /></main>
      </div>
    </div>
  );
}

export function Forbidden() {
  return <div className="mx-auto mt-16 max-w-md text-center"><ShieldAlert className="mx-auto h-10 w-10 text-warning" /><h1 className="mt-3 text-lg font-semibold">Not permitted</h1><p className="text-sm text-muted-foreground">Your role does not include this area. Being connected to the private network does not grant access by itself.</p></div>;
}
