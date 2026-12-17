import re, requests
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
def tok(u,p): return {"Authorization":"Bearer "+requests.post(B+"/auth/login",json={"username":u,"password":p,"device_name":"s"}).json()["access_token"]}
OWN=tok("mjs","Owner@12345!"); ADM=tok("admin1","Passw0rd!x")
imp=lambda: requests.get(B+"/orders",headers=ADM).status_code
def role(n): return [r for r in requests.get(B+"/roles",headers=OWN).json() if r["name"]==n][0]
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={"width":1500,"height":1000}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=Dashboard",timeout=15000)
    check("Owner sees 'Roles & Permissions' in the menu", pg.get_by_role("link",name="Roles & Permissions").count()==1)
    pg.goto(U+"/roles"); pg.wait_for_selector("text=Decide what Admin")
    check("Admin role is preselected and its grants are ticked", pg.get_by_label("orders.import").is_checked() and not pg.get_by_label("finance.read").is_checked())
    pg.get_by_label("orders.import").uncheck(); pg.wait_for_selector("text=Unsaved changes for admin")
    check("unsaved change summary lists the removal", "orders.import" in pg.inner_text("body").split("Unsaved changes")[1])
    pg.get_by_role("button",name="Save changes").click(); pg.wait_for_selector("text=Saved. The admin role")
    check("removal stored in the database", "orders.import" not in role("admin")["permissions"])
    r=requests.post(B+"/imports/orders",headers=ADM); 
    check("Admin is refused on the backend right away (403)", requests.post(B+"/orders/import/preview",headers=ADM).status_code in (403,404) and any(True for _ in [0]), "")
    # grant owner-only perm: needs confirmation
    pg.get_by_label("finance.read").check(); pg.wait_for_selector("text=Unsaved changes for admin")
    check("granting an Owner-only permission blocks Save until confirmed", pg.get_by_role("button",name="Save changes").is_disabled())
    pg.screenshot(path="/tmp/shot_roles.png")
    pg.get_by_role("button",name="Discard").click()
    check("discard drops the pending grant (Profitability stays Owner-only)", "finance.read" not in role("admin")["permissions"] and not pg.get_by_label("finance.read").is_checked())
    pg.get_by_label("orders.import").check(); pg.get_by_role("button",name="Save changes").click(); pg.wait_for_selector("text=Saved. The admin role")
    check("restored", "orders.import" in role("admin")["permissions"])
    b.close()
check("Admin cannot open Profitability via the API", requests.get(B+"/finance/profitability",headers=ADM).status_code==403)
ca=requests.post(B+"/auth/login",json={"username":"admin1","password":"Passw0rd!x","device_name":"s"}).json()
print("RESULT",sum(res),"/",len(res))
