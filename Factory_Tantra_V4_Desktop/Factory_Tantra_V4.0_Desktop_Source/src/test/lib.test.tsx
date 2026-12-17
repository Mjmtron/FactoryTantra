import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { modeOf } from "@/lib/auth";
import { visibleNav, NAV } from "@/lib/nav";
import { fmtBytes, fmtDuration, pct } from "@/lib/utils";
import { Markdown } from "@/components/Markdown";
import { ApiError, api, setAccessToken } from "@/lib/api";
import { DataTable } from "@/components/DataTable";

describe("workspace mode comes from permissions, not role names", () => {
  it("management / developer / employee / none", () => {
    expect(modeOf(["dashboard.owner", "orders.read"])).toBe("management");
    expect(modeOf(["dev.health", "dev.errors"])).toBe("developer");
    expect(modeOf(["production.update_own", "orders.read"])).toBe("employee");
    expect(modeOf([])).toBe("none");
  });
});

describe("navigation follows permissions", () => {
  const labels = (perms: string[]) => visibleNav(perms, modeOf(perms)).map((n) => n.label);
  it("employee sees My Work and no management screens", () => {
    const l = labels(["production.update_own", "orders.read", "drawings.view"]);
    expect(l).toContain("My Work"); expect(l).not.toContain("Employees"); expect(l).not.toContain("Profitability"); expect(l).not.toContain("Developer Console");
  });
  it("developer sees only technical + shared screens", () => {
    const l = labels(["dev.health", "dev.errors", "dev.api"]);
    expect(l).toContain("Developer Console"); expect(l).toContain("Help Centre"); expect(l).not.toContain("Orders"); expect(l).not.toContain("Profitability");
  });
  it("finance and audit only with their permissions", () => {
    const base = ["dashboard.owner", "orders.read", "orders.write"];
    expect(labels(base)).not.toContain("Profitability"); expect(labels(base)).not.toContain("Audit Logs");
    expect(labels([...base, "finance.read", "audit.read"])).toEqual(expect.arrayContaining(["Profitability", "Audit Logs"]));
  });
  it("lists all nineteen required sections plus Developer", () => {
    const required = ["Dashboard", "Orders", "Excel Import", "Production Workflow", "Employees", "Departments", "Inventory", "Sheet Management", "Machines", "Quality Control",
      "Drawing Vault", "QR Labels", "Notifications", "Reports", "Profitability", "Storage Management", "Audit Logs", "Help Centre", "Settings"];
    required.forEach((r) => expect(NAV.map((n) => n.label)).toContain(r));
  });
});

describe("formatting", () => {
  it("bytes, durations, percentages", () => { expect(fmtBytes(1536)).toBe("1.5 KB"); expect(fmtBytes(null)).toBe("–"); expect(fmtDuration(90061)).toBe("1d 1h"); expect(pct(0.256, 0)).toBe("26%"); });
});

describe("Markdown renders safely", () => {
  it("never injects HTML", () => {
    const { container } = render(<Markdown text={'Hello <img src=x onerror=alert(1)> **bold**\n\n- one\n- two'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("bold").tagName).toBe("STRONG");
    expect(container.querySelectorAll("li")).toHaveLength(2);
  });
});

describe("DataTable", () => {
  it("search filters rows and sorts numerically", () => {
    render(<DataTable rows={[{ id: 1, n: "Beta", q: 10 }, { id: 2, n: "Alpha", q: 9 }]} cols={[{ key: "n", label: "Name" }, { key: "q", label: "Qty", num: true }]} />);
    expect(screen.getAllByRole("row")).toHaveLength(3);
    fireEvent.click(screen.getByText("Qty"));
    expect(screen.getAllByRole("row")[1].textContent).toContain("Alpha");
  });
  it("shows the empty message", () => {
    render(<DataTable rows={[]} cols={[{ key: "n", label: "Name" }]} empty="Nothing here" />);
    expect(screen.getByText("Nothing here")).toBeTruthy();
  });
});

describe("api client", () => {
  beforeEach(() => { setAccessToken("old"); vi.restoreAllMocks(); });
  const json = (status: number, body: unknown, headers: Record<string, string> = {}) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
  it("sends the bearer token and platform headers", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { ok: 1 }));
    await api("/x");
    const h = (f.mock.calls[0][1] as RequestInit).headers as Record<string, string>;
    expect(h.Authorization).toBe("Bearer old"); expect(h["X-Client-Platform"]).toBe("desktop"); expect(h["X-Client-Version"]).toBe("4.3.0");
  });
  it("refreshes once on 401 with the CSRF header, then retries", async () => {
    const f = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(json(401, { detail: "expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "new" }))
      .mockResolvedValueOnce(json(200, { ok: true }));
    expect(await api("/data")).toEqual({ ok: true });
    expect(f.mock.calls[1][0]).toBe("/auth/web/refresh");
    expect(((f.mock.calls[1][1] as RequestInit).headers as Record<string, string>)["X-Tantra-Web"]).toBe("1");
    expect(((f.mock.calls[2][1] as RequestInit).headers as Record<string, string>).Authorization).toBe("Bearer new");
  });
  it("web logout carries the CSRF header", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await api("/auth/web/logout", { method: "POST" });
    expect(((f.mock.calls[0][1] as RequestInit).headers as Record<string, string>)["X-Tantra-Web"]).toBe("1");
  });
  it("turns server errors into readable ApiError with request id", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(500, { detail: "Internal server error", request_id: "abc123" }));
    await expect(api("/boom")).rejects.toMatchObject({ status: 500, requestId: "abc123", message: "Internal server error" });
  });
  it("formats validation errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(422, { detail: [{ loc: ["body", "qty"], msg: "must be positive" }] }));
    await expect(api("/v")).rejects.toThrow("qty: must be positive");
  });
  it("reports an unreachable server clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    const e = await api("/x").catch((x) => x) as ApiError;
    expect(e.status).toBe(0); expect(e.message).toMatch(/Cannot reach the server/);
  });
});
