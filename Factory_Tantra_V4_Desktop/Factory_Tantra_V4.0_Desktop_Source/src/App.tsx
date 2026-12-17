import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Component, type ReactNode, lazy, Suspense } from "react";
import { useAuth, type Mode } from "@/lib/auth";
import { Forbidden, Layout } from "@/components/Layout";
import { Spinner } from "@/components/ui";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import Orders, { OrderDetail } from "@/pages/Orders";
import CompaniesBin from "@/pages/CompaniesBin";
import ExcelImport from "@/pages/ExcelImport";
import Employees from "@/pages/Employees";
import DrawingVault from "@/pages/DrawingVault";
import Developer from "@/pages/Developer";
import MyWork from "@/pages/MyWork";
import Help from "@/pages/Help";
import Settings from "@/pages/Settings";
import Departments from "@/pages/Departments";
import JobTitles from "@/pages/JobTitles";
import Roles from "@/pages/Roles";
import Notifications from "@/pages/Notifications";
import Inventory from "@/pages/Inventory";
import Sheets from "@/pages/Sheets";
import Profitability from "@/pages/Profitability";
import StockValue from "@/pages/StockValue";
import Machines from "@/pages/Machines";
import Quality from "@/pages/Quality";
import {Audit, QrLabels, Reports, Storage, Workflow } from "@/pages/Lists";

class Boundary extends Component<{ children: ReactNode }, { err: Error | null }> {
  state = { err: null as Error | null };
  static getDerivedStateFromError(err: Error) { return { err }; }
  render() { return this.state.err ? <div role="alert" className="m-8 rounded border border-destructive/50 p-4"><h1 className="font-semibold">This screen hit an unexpected error</h1><p className="text-sm text-muted-foreground">{this.state.err.message}</p><button className="mt-2 underline" onClick={() => this.setState({ err: null })}>Try again</button></div> : this.props.children; }
}

function Guard({ any, children }: { any?: string[]; children: ReactNode }) {
  const { hasAny } = useAuth();
  return !any || hasAny(...any) ? <>{children}</> : <Forbidden />;
}
const home = (m: Mode) => (m === "employee" ? "/my-work" : m === "developer" ? "/developer" : "/");

function Private() {
  const { user, loading, mode } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner label="Checking your session…" />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (loc.pathname === "/" && mode !== "management") return <Navigate to={home(mode)} replace />;
  return <Layout />;
}

export default function App() {
  return (
    <Boundary>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Private />}>
          <Route index element={<Guard any={["dashboard.owner"]}><Dashboard /></Guard>} />
          <Route path="my-work" element={<MyWork />} />
          <Route path="companies-bin" element={<Guard any={["orders.write"]}><CompaniesBin /></Guard>} />
          <Route path="orders" element={<Guard any={["orders.read"]}><Orders /></Guard>} />
          <Route path="orders/:id" element={<Guard any={["orders.read"]}><OrderDetail /></Guard>} />
          <Route path="excel-import" element={<Guard any={["orders.import"]}><ExcelImport /></Guard>} />
          <Route path="workflow" element={<Guard any={["tasks.assign", "production.update_any"]}><Workflow /></Guard>} />
          <Route path="employees" element={<Guard any={["employees.read"]}><Employees /></Guard>} />
          <Route path="job-titles" element={<Guard any={["employees.read", "jobtitles.write"]}><JobTitles /></Guard>} />
          <Route path="departments" element={<Guard any={["employees.read"]}><Departments /></Guard>} />
          <Route path="inventory" element={<Guard any={["inventory.read"]}><Inventory /></Guard>} />
          <Route path="sheets" element={<Guard any={["inventory.read"]}><Sheets /></Guard>} />
          <Route path="machines" element={<Guard any={["machines.read"]}><Machines /></Guard>} />
          <Route path="quality" element={<Guard any={["production.verify", "production.correct", "inspection.record"]}><Quality /></Guard>} />
          <Route path="drawings" element={<Guard any={["drawings.manage"]}><DrawingVault /></Guard>} />
          <Route path="qr-labels" element={<Guard any={["labels.print"]}><QrLabels /></Guard>} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="reports" element={<Guard any={["reports.read"]}><Reports /></Guard>} />
          <Route path="profitability" element={<Guard any={["finance.read"]}><Profitability /></Guard>} />
          <Route path="stock-value" element={<Guard any={["finance.read"]}><StockValue /></Guard>} />
          <Route path="storage" element={<Guard any={["storage.manage"]}><Storage /></Guard>} />
          <Route path="audit" element={<Guard any={["audit.read"]}><Audit /></Guard>} />
          <Route path="developer" element={<Guard any={["dev.health", "dev.errors", "dev.api", "dev.database", "dev.network", "dev.maintenance"]}><Developer /></Guard>} />
          <Route path="help" element={<Help />} />
          <Route path="roles" element={<Guard any={["system.configure"]}><Roles /></Guard>} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Boundary>
  );
}
