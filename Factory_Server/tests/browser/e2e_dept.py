import re, requests
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"s"}).json()["access_token"]; H={"Authorization":"Bearer "+t}
uid={u["username"]:u["id"] for u in requests.get(B+"/users",headers=H).json()}
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={"width":1500,"height":950}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=Dashboard",timeout=15000)
    pg.goto(U+"/departments"); pg.wait_for_selector("text=Who works where")
    # create
    pg.get_by_role("button",name="New department").click()
    pg.get_by_label("Name").fill("Packing Cell"); pg.get_by_label("Description (optional)").fill("Packs and labels finished parts")
    pg.get_by_label("Packaging").check(); pg.get_by_role("button",name="Create").click(); pg.wait_for_selector("text=Packing Cell")
    row=pg.locator("tr",has_text="Packing Cell")
    check("created: appears in the list with description and its stage", "Packs and labels" in row.inner_text() and "Packaging" in row.inner_text(), row.inner_text().replace("\n"," | "))
    d=[x for x in requests.get(B+"/departments",headers=H).json() if x["name"]=="Packing Cell"][0]
    check("created: persisted in the database via the API", d["description"].startswith("Packs") and [p["name"] for p in d["processes"]]==["Packaging"])
    # add employee
    row.get_by_role("button",name="Manage").click(); pg.wait_for_selector("text=Manage this department")
    pg.locator("[role=dialog] select").first.select_option(label="Rajesh"); pg.get_by_role("button",name="Add",exact=True).click(); pg.wait_for_selector("text=Employee moved into this department")
    check("member added in the UI and stored", requests.get(f"{B}/departments/{d['id']}",headers=H).json()["member_count"]==1 and "Rajesh" in pg.locator("[role=dialog]").inner_text())
    # edit description
    pg.get_by_label("Description",exact=True).fill("Packs, labels and dispatches"); pg.get_by_role("button",name="Save details").click(); pg.wait_for_selector("text=Saved.")
    check("description edited and stored", requests.get(f"{B}/departments/{d['id']}",headers=H).json()["description"]=="Packs, labels and dispatches")
    # deactivate warns
    pg.get_by_role("button",name="Deactivate").click(); pg.wait_for_selector("text=Department deactivated"); 
    check("deactivated (stored)", requests.get(f"{B}/departments/{d['id']}",headers=H).json()["is_active"] is False)
    pg.get_by_role("button",name="Activate").click(); pg.wait_for_selector("text=Department activated")
    # delete is blocked by open work
    pg.get_by_role("button",name="Delete…").click(); pg.wait_for_selector("text=still carries open work")
    msg=pg.locator("[role=dialog]").inner_text()
    check("delete blocked: shows open-work message, nothing deleted", "open task" in msg and requests.get(f"{B}/departments/{d['id']}",headers=H).status_code==200)
    pg.screenshot(path="/tmp/shot_dept.png")
    other=requests.post(B+"/departments",headers=H,json={"name":"Dispatch Bay"}).json()
    pg.keyboard.press("Escape"); pg.goto(U+"/departments"); pg.wait_for_selector("text=Dispatch Bay")
    pg.locator("tr",has_text="Packing Cell").get_by_role("button",name="Manage").click(); pg.wait_for_selector("text=Manage this department")
    pg.get_by_role("button",name="Delete…").click(); pg.wait_for_selector("text=still carries open work")
    pg.get_by_label("Hand over to").select_option(label="Dispatch Bay"); pg.get_by_role("button",name="Move everything and delete").click(); pg.wait_for_timeout(1500)
    names=[x["name"] for x in requests.get(B+"/departments",headers=H).json()]
    nd=requests.get(f"{B}/departments/{other['id']}",headers=H).json()
    check("handed over: old department gone", "Packing Cell" not in names)
    check("handed over: people and stage moved to the new department", [m["name"] for m in nd["members"]]==["Rajesh"] and [p["name"] for p in nd["processes"]]==["Packaging"])
    b.close()
print("RESULT",sum(res),"/",len(res))
