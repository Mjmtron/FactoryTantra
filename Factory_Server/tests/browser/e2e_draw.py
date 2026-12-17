import re, requests
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
def tok(u,p): return {"Authorization":"Bearer "+requests.post(B+"/auth/login",json={"username":u,"password":p,"device_name":"s"}).json()["access_token"]}
OWN=tok("mjs","Owner@12345!")
for f in requests.get(B+"/drawings/folders",headers=OWN).json(): requests.delete(f"{B}/drawings/folders/{f['id']}",headers=OWN)
orders={o["order_number"]:o for o in requests.get(B+"/orders",headers=OWN).json()}
oid=orders["124"]["id"]
def login(b,user,pw):
    c=b.new_context(viewport={"width":1500,"height":950}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill(user); pg.get_by_label(re.compile("pass",re.I)).first.fill(pw)
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=My Work" if user!="mjs" else "text=Dashboard",timeout=15000); return pg
with sync_playwright() as p:
    b=p.chromium.launch(); pg=login(b,"mjs","Owner@12345!")
    pg.goto(U+"/drawings"); pg.wait_for_selector("text=Drawing Vault"); pg.wait_for_timeout(1500)
    check("no 'browsing not enabled' banner (root with a SPACE in its name is accepted)", "Folder browsing is not enabled" not in pg.inner_text("body"))
    pg.get_by_role("button",name="Browse Drawing Library").click(); pg.wait_for_selector("text=Only folders inside the approved")
    pg.get_by_text("Ref PDF",exact=True).first.click(); pg.wait_for_selector("text=Register this folder & scan",timeout=8000)
    check("browse dialog lists the approved root and opens it", "mj Industry" in pg.locator("[role=dialog]").inner_text())
    pg.get_by_role("button",name="Register this folder & scan").click(); pg.wait_for_selector("text=Reference",timeout=3000) if False else pg.wait_for_timeout(2500)
    st=requests.get(B+"/drawings/library/status",headers=OWN).json()
    names={f["filename"] for f in requests.get(B+"/drawings",headers=OWN).json()}
    check("registered + scanned: the 3 PDFs in the sub-folder were indexed recursively", {"U-1 Rev A.pdf","U-2_RevB.pdf","U-3 R2.pdf"} <= names, f"indexed={st['total_indexed']}")
    pg.screenshot(path="/tmp/shot_vault.png")
    # order -> link all certain matches
    pg.goto(U+f"/orders/{oid}"); pg.wait_for_selector("text=Order 124")
    pg.wait_for_selector("text=need attention",timeout=8000)
    check("order page warns that parts have drawings available but not linked", "3 of 3 parts need attention" in pg.inner_text("body"))
    pg.get_by_role("button",name="Link all certain matches").click(); pg.wait_for_selector("text=Linked all certain matches",timeout=8000)
    pg.wait_for_timeout(1500)
    check("after linking: no drawing warnings left on the order", "need attention" not in pg.inner_text("body"))
    av=requests.get(f"{B}/drawings/orders/{oid}/availability",headers=OWN).json()
    check("API: every part of the order is 'ok'", av["ok"]==3 and av["problems"]==0, str([x['state'] for x in av['parts']]))
    # preview in UI
    btns=pg.get_by_role("button",name=re.compile("preview|open|view",re.I))
    n=btns.count(); 
    if n: btns.first.click(); pg.wait_for_selector("iframe[title='Drawing PDF']",timeout=8000)
    check("UI: a part's drawing opens in the preview dialog", pg.locator("iframe[title='Drawing PDF']").count()==1, f"{n} candidate buttons")
    pg.screenshot(path="/tmp/shot_preview.png")
    import fitz
    comps=[c["component_id"] for c in av["parts"]]
    texts=[]
    for cid in comps:
        r=requests.get(f"{B}/drawings/components/{cid}/file",headers=OWN); texts.append(fitz.open(stream=r.content,filetype="pdf")[0].get_text().strip())
    check("each part opens ITS OWN pdf", sorted(texts)==["U-1 bracket","U-2 plate","U-3 cover"], str(texts))
    # worker flow: rajesh takes Part 1 of order 124, suresh (colleague) also opens the drawing
    tasks=[t for t in requests.get(B+"/tasks",headers=OWN,params={"limit":500}).json() if t.get("process")=="Laser Cutting" and t.get("component_id") in comps]
    t1=sorted(tasks,key=lambda t:t["component_id"])[0]
    RA=tok("rajesh","Passw0rd!x"); SU=tok("suresh","Passw0rd!x")
    requests.post(f"{B}/tasks/{t1['id']}/claim",headers=RA)
    w=login(b,"rajesh","Passw0rd!x"); w.goto(U+"/my-work"); w.wait_for_selector("text=Laser Cutting")
    card=w.locator("div.rounded-lg, div.rounded-xl, div.rounded").filter(has_text="Order 124").filter(has=w.get_by_role("button",name="Open drawing")).last
    card.get_by_role("button",name="Open drawing").click(); w.wait_for_selector("iframe[title='Drawing PDF']",timeout=10000)
    check("worker: 'Open drawing' on his task shows the PDF", w.locator("iframe[title='Drawing PDF']").count()==1)
    check("colleague (not joined) can open the same part's drawing", requests.get(f"{B}/drawings/components/{t1['component_id']}/file",headers=SU).status_code==200)
    b.close()
print("RESULT",sum(res),"/",len(res))
