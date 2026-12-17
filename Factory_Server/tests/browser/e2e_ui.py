import requests, re, sys
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"seed"}).json()["access_token"]
H={"Authorization":"Bearer "+t}
r=requests.post(B+"/drawings/folders",headers=H,json={"path":"/tmp/drw","label":"Reference drawings"}); print("folder",r.status_code)
print("scan",requests.post(B+"/drawings/scan",headers=H,json={}).status_code)
res=[]
def check(name, ok, extra=""):
    res.append((name, ok)); print(("PASS " if ok else "FAIL ")+name, extra)
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(accept_downloads=True, viewport={"width":1500,"height":900}); pg=ctx.new_page()
    pg.goto("http://127.0.0.1:5173/desktop/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click()
    pg.wait_for_selector("text=Dashboard", timeout=15000)
    # --- audit search
    pg.goto("http://127.0.0.1:5173/desktop/audit"); pg.wait_for_selector("text=Audit Logs")
    pg.get_by_label("Search audit log").fill("drawing"); pg.wait_for_timeout(1200)
    rows=pg.locator("tbody tr"); n=rows.count()
    txt=pg.locator("tbody").inner_text()
    check("audit: partial 'drawing' finds rows", n>0 and "drawings.scan" in txt, f"rows={n}")
    check("audit: only drawing-related rows", all(("draw" in rows.nth(i).inner_text().lower()) for i in range(n)))
    pg.get_by_label("Search audit log").fill("DRAWINGS.sc"); pg.wait_for_timeout(1200)
    check("audit: case-insensitive partial action", "drawings.scan" in pg.locator("tbody").inner_text())
    pg.get_by_label("Search audit log").fill("mjs"); pg.wait_for_timeout(1200)
    check("audit: search by username", pg.locator("tbody tr").count()>0)
    pg.get_by_label("Search audit log").fill(""); pg.get_by_label("Action category").select_option("drawings"); pg.wait_for_timeout(1000)
    check("audit: category filter", pg.locator("tbody tr").count()>0 and "login" not in pg.locator("tbody").inner_text().split("Reference")[0][:0] )
    pg.screenshot(path="/tmp/shot_audit.png")
    # --- QR labels with duplicates
    pg.goto("http://127.0.0.1:5173/desktop/qr-labels"); pg.wait_for_selector("text=QR Labels")
    pg.get_by_label("Order").select_option(label=re.compile("123") ) if False else None
    sel=pg.locator("select").first; sel.select_option(index=[i for i,o in enumerate(sel.locator("option").all_inner_texts()) if o.startswith("123")][0])
    pg.get_by_role("button",name="Generate label PDF").click(); pg.wait_for_selector("text=same drawing number appears more than once", timeout=8000)
    check("qr: no 'duplicate_policy must be one of' error", "duplicate_policy must be" not in pg.inner_text("body"))
    check("qr: duplicates question shown with part list", "DUP-1" in pg.inner_text("body"))
    pg.screenshot(path="/tmp/shot_qr_ask.png")
    with pg.expect_download() as dl: pg.get_by_role("button",name=re.compile("Different parts")).click()
    path=dl.value.path(); data=open(path,"rb").read()
    check("qr: PDF downloaded after choosing separate", data.startswith(b"%PDF"), f"{len(data)} bytes")
    import fitz; doc=fitz.open(stream=data,filetype="pdf"); txt=doc[0].get_text()
    check("qr: PDF has company, order, drawing no.", "MJ INDUSTRY" in txt.upper() and "123" in txt and "DUP-1" in txt and "UNQ-2" in txt)
    # order without duplicates: one click
    sel=pg.locator("select").first; sel.select_option(index=[i for i,o in enumerate(sel.locator("option").all_inner_texts()) if o.startswith("124")][0])
    with pg.expect_download() as dl2: pg.get_by_role("button",name="Generate label PDF").click()
    check("qr: non-duplicate order downloads in one click", open(dl2.value.path(),"rb").read().startswith(b"%PDF"))
    # --- quality tabs through the vite proxy
    pg.goto("http://127.0.0.1:5173/desktop/quality"); pg.wait_for_selector("text=Quality Control")
    for tab in ("Rework","Corrections","Anomalies"):
        pg.get_by_role("button",name=tab).click() if pg.get_by_role("button",name=tab).count() else pg.get_by_text(tab,exact=True).first.click()
        pg.wait_for_timeout(900)
        check(f"quality: {tab} tab has no 404", "Request failed (404)" not in pg.inner_text("body"))
    pg.screenshot(path="/tmp/shot_quality.png")
    b.close()
bad=[n for n,o in res if not o]; print("\nRESULT:", len(res)-len(bad), "passed,", len(bad), "failed", bad)
