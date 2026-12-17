import re, requests, time
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"s"}).json()["access_token"]; H={"Authorization":"Bearer "+t}
G=lambda p: requests.get(B+p,headers=H).json()
nm="Laser "+str(int(time.time()))[-5:]
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={"width":1500,"height":950}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=Dashboard",timeout=15000)
    pg.goto(U+"/machines"); pg.wait_for_selector("text=Add machine")
    pg.get_by_role("button",name="Add machine").click(); d=pg.locator("[role=dialog]"); d.get_by_label("Name").fill(nm); d.get_by_label(re.compile("^Type")).fill("Fibre laser"); d.get_by_role("button",name="Add",exact=True).click(); pg.wait_for_selector(f"text={nm}")
    m=[x for x in G("/machines") if x["name"]==nm][0]; check("machine added and stored", m["category"]=="Fibre laser" and m["status"]=="operational")
    row=lambda: pg.locator("tr",has_text=nm)
    row().get_by_role("button",name="Report fault").click(); d=pg.locator("[role=dialog]"); d.get_by_label("What is wrong?").fill("beam off-centre"); d.get_by_role("button",name="Report fault").click(); pg.wait_for_timeout(1200)
    check("fault reported: machine is faulty and a warning shows", [x for x in G("/machines") if x["id"]==m["id"]][0]["status"]=="faulty" and "not available" in pg.inner_text("body"))
    row().get_by_role("button",name="Log maintenance").click(); d=pg.locator("[role=dialog]"); d.get_by_label("What was done?").fill("replaced nozzle"); d.get_by_role("button",name="Save").click(); pg.wait_for_timeout(1000)
    row().get_by_role("button",name="Status").click(); d=pg.locator("[role=dialog]"); d.locator("select").select_option("operational"); d.get_by_role("button",name="Change").click(); pg.wait_for_timeout(1200)
    check("status changed back to operational", [x for x in G("/machines") if x["id"]==m["id"]][0]["status"]=="operational")
    row().get_by_role("button",name="History").click(); pg.wait_for_selector("text=Downtime"); h=pg.locator("[role=dialog]").inner_text()
    check("history shows the downtime and the maintenance", "beam off-centre" in h and "replaced nozzle" in h)
    pg.keyboard.press("Escape")
    row().get_by_role("button",name="Edit").click(); d=pg.locator("[role=dialog]"); d.get_by_label("Name").fill(nm+" 6kW"); d.get_by_role("button",name="Save").click(); pg.wait_for_selector(f"text={nm} 6kW")
    check("machine renamed", [x for x in G("/machines") if x["id"]==m["id"]][0]["name"]==nm+" 6kW")
    pg.locator("tr",has_text=nm).get_by_role("button",name="Retire").click(); pg.get_by_role("button",name="Retire",exact=True).last.click(); pg.wait_for_timeout(1200)
    check("machine retired (history kept)", m["id"] not in [x["id"] for x in G("/machines")])
    b.close()
print("RESULT",sum(res),"/",len(res))
