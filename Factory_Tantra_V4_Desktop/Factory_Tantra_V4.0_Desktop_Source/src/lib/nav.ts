import { KeyRound, BarChart3, Boxes, ClipboardList, Cog, FileSpreadsheet, FileText, FolderArchive, GitBranch, HardDrive, HelpCircle, LayoutDashboard,
  Layers, Network, PackageSearch, QrCode, ScrollText, Settings, ShieldCheck, Terminal, Users, Bell, Wallet, Wrench, Building2, Hammer, type LucideIcon } from "lucide-react";
import type { Mode } from "./auth";

export type NavItem = { to: string; label: string; icon: LucideIcon; any?: string[]; modes?: Mode[]; help?: string };
/** Navigation per the V4.0 brief. An entry shows only if the signed-in user holds one of its permissions (and is in one of its modes). */
export const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, any: ["dashboard.owner"], help: "owner-dashboard" },
  { to: "/my-work", label: "My Work", icon: Hammer, modes: ["employee"], help: "employee-my-work" },
  { to: "/orders", label: "Orders", icon: ClipboardList, any: ["orders.write", "orders.read"], modes: ["management"], help: "admin-orders" },
  { to: "/companies-bin", label: "Companies & Bin", icon: Building2, any: ["orders.write"], modes: ["management"] },
  { to: "/excel-import", label: "Excel Import", icon: FileSpreadsheet, any: ["orders.import"], help: "admin-excel-import" },
  { to: "/workflow", label: "Production Workflow", icon: GitBranch, any: ["tasks.assign", "production.update_any"], help: "admin-workflow" },
  { to: "/employees", label: "Employees", icon: Users, any: ["employees.read"], help: "admin-employees" },
  { to: "/departments", label: "Departments", icon: Building2, any: ["employees.read"], help: "admin-departments" },
  { to: "/job-titles", label: "Job Titles", icon: Hammer, any: ["employees.read", "jobtitles.write"], help: "admin-employees" },
  { to: "/inventory", label: "Inventory", icon: Boxes, any: ["inventory.read"], help: "admin-inventory" },
  { to: "/sheets", label: "Sheet Management", icon: Layers, any: ["inventory.read"], help: "admin-sheets" },
  { to: "/machines", label: "Machines", icon: Cog, any: ["machines.read"], modes: ["management"], help: "admin-machines" },
  { to: "/quality", label: "Quality Control", icon: ShieldCheck, any: ["production.verify", "production.correct", "inspection.record"], modes: ["management"], help: "admin-quality" },
  { to: "/drawings", label: "Drawing Vault", icon: FolderArchive, any: ["drawings.manage"], help: "admin-drawing-vault" },
  { to: "/qr-labels", label: "QR Labels", icon: QrCode, any: ["labels.print"], help: "admin-qr-labels" },
  { to: "/notifications", label: "Notifications", icon: Bell, help: "owner-notifications" },
  { to: "/reports", label: "Reports", icon: BarChart3, any: ["reports.read"], help: "owner-reports" },
  { to: "/profitability", label: "Profitability", icon: Wallet, any: ["finance.read"], help: "owner-profitability" },
  { to: "/stock-value", label: "Stock Value", icon: Wallet, any: ["finance.read"], help: "owner-profitability" },
  { to: "/storage", label: "Storage Management", icon: HardDrive, any: ["storage.manage"], help: "admin-storage" },
  { to: "/audit", label: "Audit Logs", icon: ScrollText, any: ["audit.read"], help: "owner-audit" },
  { to: "/developer", label: "Developer Console", icon: Terminal, any: ["dev.health", "dev.errors", "dev.api", "dev.database", "dev.network", "dev.maintenance"], help: "developer-console" },
  { to: "/roles", label: "Roles & Permissions", icon: KeyRound, any: ["system.configure"], help: "owner-settings" },
  { to: "/help", label: "Help Centre", icon: HelpCircle },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function visibleNav(perms: string[], mode: Mode): NavItem[] {
  const p = new Set(perms);
  return NAV.filter((n) => (!n.any || n.any.some((x) => p.has(x))) && (!n.modes || n.modes.includes(mode) || (mode === "management" && n.modes.includes("management"))));
}
export const ICONS = { Network, PackageSearch, FileText, Wrench };
