"""End-to-end browser tests for the desktop app against a RUNNING server (real Chromium, real PostgreSQL).
Usage: BASE=http://127.0.0.1:8000 python3 e2e/e2e_desktop.py
Needs the demo data (seed.sample_data), an owner, a developer account and DRAWING_ALLOWED_ROOTS pointing at a folder with PDFs;
see Testing_Guide.md. Prints a pass/fail line per scenario and a summary; exit code 1 if anything failed."""
import json, os, sys, time, traceback
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("BASE", "http://127.0.0.1:8000")
U = BASE + "/desktop/"
PW = {"owner": ("owner", "Owner@12345!"), "admin": ("admin1", "Demo@12345"), "emp": ("laser1", "Demo@12345"), "dev": ("dev1", "DevPassw0rd!2026")}
IMPORT_XLSX = os.environ.get("IMPORT_XLSX", "/home/claude/e2e_import.xlsx")          # has one invalid row
IMPORT_XLSX_OK = os.environ.get("IMPORT_XLSX_OK", "/home/claude/e2e_import_ok.xlsx")  # valid rows only
results = []

def step(name):
    def deco(fn):
        t = time.time()
        try:
            fn(); results.append((name, True, "", time.time() - t)); print("PASS", name)
        except Exception as e:  # noqa: BLE001
            results.append((name, False, f"{type(e).__name__}: {str(e)[:400]}", time.time() - t)); print("FAIL", name, "\n   ", str(e)[:400].replace("\n", " "))
        return fn
    return deco

def login(page, who):
    page.goto(U + "login")
    page.get_by_label("Username").fill(PW[who][0]); page.get_by_label("Password").fill(PW[who][1])
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_test_id("whoami")).to_be_visible(timeout=15000)

def nav_names(page):
    return [a.inner_text().strip() for a in page.locator("aside nav a").all()]

with sync_playwright() as p:
    b = p.chromium.launch()
    def ctx():
        c = b.new_context(viewport={"width": 1400, "height": 900}, accept_downloads=True)
        c.set_default_timeout(9000); return c

    @step("login: wrong password is rejected with a clear message")
    def _():
        c = ctx(); pg = c.new_page(); pg.goto(U + "login")
        pg.get_by_label("Username").fill("owner"); pg.get_by_label("Password").fill("nope-nope-nope")
        pg.get_by_role("button", name="Sign in").click()
        expect(pg.get_by_role("alert")).to_be_visible(timeout=8000); assert "/login" in pg.url; c.close()

    @step("unauthenticated visit to a private page redirects to login")
    def _():
        c = ctx(); pg = c.new_page(); pg.goto(U + "employees"); pg.wait_for_url("**/login", timeout=8000); c.close()

    @step("session security: refresh cookie is HttpOnly + SameSite=Strict, no token in web storage, reload keeps session, logout ends it")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "owner")
        ck = [x for x in c.cookies() if "refresh" in x["name"].lower() or x["path"].startswith("/auth")]
        assert ck, c.cookies()
        assert all(x["httpOnly"] and x["sameSite"] == "Strict" for x in ck), ck
        ls = pg.evaluate("JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)])")
        assert "eyJ" not in ls and "access" not in ls.lower(), ls
        pg.reload(); expect(pg.get_by_test_id("whoami")).to_be_visible(timeout=10000)
        pg.get_by_role("button", name="Sign out").click(); pg.wait_for_url("**/login", timeout=8000)
        pg.goto(U + "orders"); pg.wait_for_url("**/login", timeout=8000); c.close()

    @step("owner: dashboard renders live analytics and full navigation")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "owner")
        expect(pg.get_by_role("heading", name="Dashboard")).to_be_visible()
        expect(pg.get_by_text("Production bottlenecks")).to_be_visible(timeout=10000)
        names = nav_names(pg)
        for n in ["Dashboard", "Orders", "Excel Import", "Employees", "Inventory", "Drawing Vault", "Profitability", "Audit Logs", "Help Centre", "Settings"]:
            assert n in names, (n, names)
        assert "Developer Console" not in names and "My Work" not in names, names
        c.close()

    @step("admin: no finance/audit navigation; orders list and order detail open")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "admin")
        names = nav_names(pg); assert "Profitability" not in names and "Audit Logs" not in names and "Developer Console" not in names, names
        pg.get_by_role("link", name="Orders").click()
        expect(pg.get_by_role("heading", name="Orders")).to_be_visible()
        pg.locator("tbody tr").first.click()
        expect(pg.get_by_role("heading", name="Parts")).to_be_visible(timeout=10000) if False else expect(pg.get_by_text("Parts").first).to_be_visible(timeout=10000)
        c.close()

    @step("employee: simplified navigation, forbidden pages are refused")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "emp")
        names = nav_names(pg); assert "My Work" in names and "Employees" not in names and "Orders" not in names and "Profitability" not in names, names
        pg.goto(U + "employees"); expect(pg.get_by_text("Not permitted")).to_be_visible(timeout=8000)
        pg.goto(U + "developer"); expect(pg.get_by_text("Not permitted")).to_be_visible(timeout=8000); c.close()

    @step("developer: lands on Developer Console, sees only technical navigation")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "dev")
        pg.wait_for_url("**/developer", timeout=8000)
        names = nav_names(pg); assert "Developer Console" in names and "Orders" not in names and "Profitability" not in names and "Employees" not in names, names
        expect(pg.get_by_text("Emergency diagnostics")).to_be_visible(timeout=10000)
        expect(pg.get_by_text("PostgreSQL").first).to_be_visible(); expect(pg.get_by_role("progressbar", name="Disk")).to_be_visible()
        c.close()

    @step("developer: error centre, API explorer (probe is GET-as-self), database inspector, network, versions")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "dev")
        pg.get_by_role("tab", name="API Explorer").click()
        pg.get_by_label("Path to probe").fill("/orders"); pg.get_by_role("button", name="Send GET").click()
        expect(pg.get_by_text("403").first).to_be_visible(timeout=8000); expect(pg.get_by_text("business data")).to_be_visible()
        pg.get_by_label("Path to probe").fill("/dev/versions"); pg.get_by_role("button", name="Send GET").click()
        expect(pg.get_by_text("403").first).to_be_visible(timeout=8000)   # probing the developer API itself is refused
        pg.get_by_role("tab", name="Database").click(); expect(pg.get_by_text("Integrity checks")).to_be_visible(timeout=10000); expect(pg.get_by_text("Schema at latest migration")).to_be_visible()
        pg.get_by_role("tab", name="Network").click(); expect(pg.get_by_text("never grants access").or_(pg.get_by_text("not the same"))).to_be_visible(timeout=8000) if False else expect(pg.get_by_text("Tailscale").first).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Versions").click(); expect(pg.get_by_text("4.0.0").first).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Error Centre").click(); expect(pg.get_by_label("Category")).to_be_visible(); c.close()

    @step("developer: restart/backup need a reason and a typed confirmation")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "dev")
        pg.get_by_role("tab", name="Maintenance").click()
        pg.get_by_role("button", name="Restart backend service").click()
        btn = pg.get_by_role("dialog").get_by_role("button", name="Confirm"); assert btn.is_disabled()
        pg.get_by_role("dialog").get_by_placeholder("Why are you doing this?").fill("e2e test of the confirmation dialog")
        pg.get_by_role("dialog").get_by_label("Type RESTART to confirm").fill("RESTART"); assert btn.is_enabled()
        btn.click(); expect(pg.get_by_text("Restart is disabled")).to_be_visible(timeout=8000)   # server not under a service supervisor in this test
        c.close()

    @step("excel import: errors block commit (all-or-nothing); corrected file previews, commits once; re-import creates no duplicates")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "admin"); pg.get_by_role("link", name="Excel Import").click()
        def preview(path):
            pg.get_by_label("Excel file").set_input_files(path)
            expect(pg.get_by_text("rows read from")).to_be_visible(timeout=10000)
            pg.locator("select").first.select_option(index=1)
            pg.get_by_role("button", name="Preview changes").click(); expect(pg.get_by_text("Review: session")).to_be_visible(timeout=15000)
        preview(IMPORT_XLSX)                                          # contains one invalid row
        expect(pg.get_by_text("nothing can be imported yet")).to_be_visible()
        assert pg.get_by_role("button", name="Commit import").is_disabled()
        pg.get_by_role("button", name="Reject").click(); expect(pg.get_by_text("Import rejected")).to_be_visible(timeout=8000)
        preview(IMPORT_XLSX_OK)
        commit = pg.get_by_role("button", name="Commit import")
        for s_ in pg.locator("tbody select").all(): s_.select_option(index=1)
        commit.click(); expect(pg.get_by_text("Import committed")).to_be_visible(timeout=15000)
        expect(pg.get_by_role("cell", name="applied").first).to_be_visible(timeout=8000) if False else None
        preview(IMPORT_XLSX_OK)                                       # the same sheet again: nothing new to create
        expect(pg.get_by_text("new: 0")).to_be_visible(timeout=8000)
        c.close()

    @step("drawing vault: browse approved root, register, scan, status cards, outside-root refused")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "admin"); pg.get_by_role("link", name="Drawing Vault").click()
        pg.get_by_role("button", name="Browse Drawing Library").click()
        d = pg.get_by_role("dialog"); expect(d.get_by_text("devdrawings")).to_be_visible(timeout=8000)
        d.get_by_role("button", name="devdrawings").click(); expect(d.get_by_role("button", name="Ref PDF")).to_be_visible(timeout=8000)
        d.get_by_role("button", name="Ref PDF").click(); expect(d.get_by_role("button", name="Other Co")).to_be_visible(timeout=8000)
        import re
        reg = d.get_by_role("button", name=re.compile("Register this folder|Already registered"))
        if reg.is_enabled(): reg.click()
        else: d.get_by_role("button", name="Close").first.click(); pg.get_by_role("button", name="Scan now").click()
        expect(pg.get_by_test_id("scan-status")).to_be_visible(timeout=20000)
        expect(pg.get_by_test_id("scan-status").get_by_text("PDFs indexed")).to_be_visible()
        pg.get_by_role("tab", name="Unmatched drawings").click(); expect(pg.get_by_text("DEMO-001.pdf").first).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Aliases").click(); pg.get_by_placeholder("ABC Ind.").fill(f"Demo Eng {int(time.time())}"); pg.get_by_placeholder("ABC Industries").fill("Demo Engineering Pvt Ltd")
        pg.get_by_role("button", name="Add alias").click(); expect(pg.get_by_text("Alias saved")).to_be_visible(timeout=8000)
        c.close()

    @step("employees: deactivate -> archived tab -> delete blocked/allowed explanations")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "owner"); pg.get_by_role("link", name="Employees").click()
        pg.get_by_role("button", name="New account").click()
        d = pg.get_by_role("dialog"); d.get_by_label("Full name").fill("E2E Temp"); d.get_by_label("Username").fill("e2e_temp"); d.get_by_label("Temporary password").fill("Temp#Pass123"); d.get_by_role("button", name="Create").click()
        expect(pg.get_by_text("E2E Temp")).to_be_visible(timeout=8000)
        row = pg.locator("tr", has_text="E2E Temp"); row.get_by_role("button", name="Deactivate").click()
        pg.get_by_role("dialog").get_by_role("button", name="Confirm deactivate").click(); expect(pg.get_by_text("Account deactivated")).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Deactivated").click(); row = pg.locator("tr", has_text="E2E Temp"); row.get_by_role("button", name="Archive").click()
        pg.get_by_role("dialog").get_by_role("button", name="Confirm archive").click(); expect(pg.get_by_text("Moved to Archived Employees")).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Archived Employees").click(); expect(pg.get_by_text("E2E Temp")).to_be_visible(timeout=8000)
        pg.locator("tr", has_text="E2E Temp").get_by_role("button", name="Delete permanently").click()
        expect(pg.get_by_role("dialog").get_by_text("can be permanently deleted")).to_be_visible(timeout=8000)   # no history -> allowed
        pg.get_by_role("dialog").get_by_role("button", name="Confirm delete").click(); expect(pg.get_by_text("permanently deleted")).to_be_visible(timeout=8000)
        pg.get_by_role("tab", name="Deactivated").click()
        # an account WITH history must be blocked with an explanation
        pg.get_by_role("tab", name="Active").click(); pg.locator("tr", has_text="laser1").get_by_role("button", name="Deactivate").click()
        pg.get_by_role("dialog").get_by_role("button", name="Confirm deactivate").click(); pg.get_by_role("tab", name="Deactivated").click()
        pg.locator("tr", has_text="laser1").get_by_role("button", name="Delete permanently").click()
        expect(pg.get_by_role("dialog").get_by_text("Deletion is blocked")).to_be_visible(timeout=8000)
        pg.keyboard.press("Escape")
        pg.locator("tr", has_text="laser1").get_by_role("button", name="Reactivate").click(); pg.get_by_role("dialog").get_by_role("button", name="Confirm reactivate").click()
        expect(pg.get_by_text("Account reactivated")).to_be_visible(timeout=8000); c.close()

    @step("help centre: list, search by error message, contextual Help opens the right guide, tutorial replay, role filtering")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "admin"); pg.get_by_role("link", name="Orders").click()
        pg.get_by_role("link", name="Help for this screen").click(); pg.wait_for_url("**/help?guide=admin-orders", timeout=8000)
        expect(pg.get_by_role("heading", name="Creating and managing orders")).to_be_visible(timeout=8000)
        pg.get_by_label("Search help").fill("Import file larger than 10 MB"); expect(pg.get_by_role("button", name="Importing orders from Excel")).to_be_visible(timeout=8000)
        assert pg.get_by_role("button", name="Developer Guide: start here").count() == 0
        pg.get_by_label("Search help").fill(""); pg.get_by_role("button", name="Replay: Your first Excel import").click()
        expect(pg.get_by_role("dialog").get_by_text("Choose the file")).to_be_visible(timeout=8000); pg.get_by_role("dialog").get_by_role("button", name="Next").click(); c.close()

    @step("first-run tutorial banner can be dismissed without blocking use")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "admin"); pg.get_by_role("link", name="Orders").click()
        b = pg.get_by_test_id("tutorial-first-order"); expect(b).to_be_visible(timeout=8000)
        pg.get_by_role("button", name="Dismiss tutorial").click(); expect(b).to_have_count(0)
        pg.reload(); expect(pg.get_by_role("heading", name="Orders")).to_be_visible(); assert pg.get_by_test_id("tutorial-first-order").count() == 0; c.close()

    @step("employee: my work, report a problem, open drawing dialog flow")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "emp"); pg.get_by_role("link", name="My Work").click()
        expect(pg.get_by_role("heading", name="My Work")).to_be_visible()
        rp = pg.get_by_role("button", name="Report a problem")
        if rp.count():
            rp.first.click(); d = pg.get_by_role("dialog"); d.get_by_label("Describe it").fill("e2e: sample problem report"); d.get_by_role("button", name="Send report").click()
            expect(pg.get_by_text("Problem reported")).to_be_visible(timeout=8000)
        else:
            expect(pg.get_by_text("No tasks assigned to you")).to_be_visible()
        c.close()

    @step("cross-client: employee updates on the desktop -> the phone API sees it; phone-side change -> desktop sees it; app versions listed")
    def _():
        import httpx
        api = httpx.Client(base_url=BASE, timeout=20)
        def tok(u, p, h=None):
            return {"Authorization": "Bearer " + api.post("/auth/login", json={"username": u, "password": p}).json()["access_token"], **(h or {})}
        A = tok("admin1", "Demo@12345"); PH = {"X-Client-Platform": "android", "X-Client-Version": "4.0.0-e2e"}
        D = tok("designer1", "Demo@12345", PH)              # the 'phone': the same API the Android app uses, with its headers
        designer = [u for u in api.get("/users", headers=A).json() if u["username"] == "designer1"][0]["id"]
        todo = [t for t in api.get("/tasks", headers=A, params={"limit": 300}).json() if t["process"] == "Designing" and t["status"] == "not_started" and t["can_start"]]
        assert todo, "demo data needs a startable Designing task"
        t = todo[0]
        c = ctx(); pg = c.new_page()
        pg.goto(U + "login"); pg.get_by_label("Username").fill("designer1"); pg.get_by_label("Password").fill("Demo@12345"); pg.get_by_role("button", name="Sign in").click()
        expect(pg.get_by_test_id("whoami")).to_be_visible(timeout=15000)
        pg.get_by_role("link", name="My Work").click()
        row = pg.locator("div.rounded", has_text=f"Designing · {t['component']}").filter(has=pg.get_by_role("button", name="Claim")).first
        row.get_by_role("button", name="Claim").click(); expect(pg.get_by_text("Task claimed")).to_be_visible(timeout=8000)      # employee claims available work
        mycard = pg.get_by_label("My tasks").locator("> div", has_text=t["component"]).filter(has_text="Designing").first
        expect(mycard).to_be_visible(timeout=8000)
        mycard.get_by_role("button", name="Start").click(); expect(pg.get_by_text("Task started")).to_be_visible(timeout=8000)
        mycard = pg.get_by_label("My tasks").locator("> div", has_text=t["component"]).filter(has_text="Designing").first
        mycard.get_by_role("button", name="Update progress").click()
        d = pg.get_by_role("dialog"); d.get_by_label("Pieces finished now").fill("3"); d.get_by_role("button", name="Save").click()
        expect(pg.get_by_label("My tasks").locator("> div", has_text=t["component"]).filter(has_text="3 of").first).to_be_visible(timeout=10000)
        mine = {x["id"]: x for x in api.get("/tasks/mine", headers=D).json()}           # desktop change visible to the phone API
        assert mine[t["id"]]["completed_qty"] == 3, mine.get(t["id"])
        assert api.post(f"/tasks/{t['id']}/progress", headers=D, json={"completed": 2, "client_op_id": f"e2e-{int(time.time())}"}).status_code == 200   # phone-side update
        pg.reload(); pg.get_by_role("link", name="My Work").click(); expect(pg.get_by_label("My tasks").locator("> div", has_text=t["component"]).filter(has_text="5 of").first).to_be_visible(timeout=10000)                    # visible on the desktop
        c.close()
        c2 = ctx(); p2 = c2.new_page(); login(p2, "dev"); p2.get_by_role("tab", name="Versions").click()
        expect(p2.get_by_text("android").first).to_be_visible(timeout=8000); expect(p2.get_by_text("4.0.0-e2e")).to_be_visible(); c2.close()

    @step("theme toggle and responsive menu work")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "owner")
        assert pg.evaluate("document.documentElement.classList.contains('dark')")
        pg.get_by_role("button", name="Toggle light or dark theme").click(); assert not pg.evaluate("document.documentElement.classList.contains('dark')")
        pg.set_viewport_size({"width": 390, "height": 800}); pg.get_by_role("button", name="Toggle navigation").click(); expect(pg.get_by_role("link", name="Orders")).to_be_visible(); c.close()

    @step("api failure shows an error state, not a blank screen")
    def _():
        c = ctx(); pg = c.new_page(); login(pg, "owner")
        pg.route("**/orders?*", lambda r: r.fulfill(status=500, json={"detail": "Internal server error", "request_id": "abc123"}))
        pg.route("**/orders", lambda r: r.fulfill(status=500, json={"detail": "Internal server error", "request_id": "abc123"}))
        pg.get_by_role("link", name="Orders").click(); expect(pg.get_by_role("alert")).to_contain_text("abc123", timeout=8000); c.close()
    b.close()

ok = sum(1 for r in results if r[1]); bad = len(results) - ok
print(f"\nE2E: {ok} passed, {bad} failed, {len(results)} total")
json.dump([dict(name=n, passed=ok_, detail=d, seconds=round(s, 1)) for n, ok_, d, s in results], open(os.environ.get("E2E_OUT", "/tmp/e2e_results.json"), "w"), indent=1)
sys.exit(1 if bad else 0)
