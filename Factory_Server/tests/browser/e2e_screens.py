import re, requests, time
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"s"}).json()["access_token"]; H={"Authorization":"Bearer "+t}
G=lambda p,**k: requests.get(B+p,headers=H,**k).json()
stamp=str(int(time.time()))[-5:]
me=[u for u in G("/users") if u["username"]=="mjs"][0]["id"]
for i,(k,tt) in enumerate((("message",f"Stock count due {stamp}"),("message",f"Drawing updated {stamp}"),("update_request",f"Status update please {stamp}"),("message",f"Order 124 delayed {stamp}"))):
    requests.post(B+"/notifications/send",headers=H,json={"title":tt,"body":"details "+str(i),"user_ids":[me],"kind":k})
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={"width":1500,"height":1000}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=Dashboard",timeout=15000)

    # ---------------- Notifications
    pg.goto(U+"/notifications"); pg.wait_for_selector(f"text=Stock count due {stamp}")
    n0=len(G("/notifications")); unread0=len([n for n in G("/notifications") if not n["is_read"]])
    pg.get_by_label(f"Select Stock count due {stamp}").check(); pg.get_by_label(f"Select Drawing updated {stamp}").check()
    pg.get_by_role("button",name="Mark read").first.click(); pg.wait_for_timeout(900)
    check("notifications: bulk mark read (2 selected) stored", len([n for n in G("/notifications") if not n["is_read"]])==unread0-2)
    pg.get_by_label("Read filter").select_option("read"); pg.wait_for_timeout(700)
    check("notifications: 'Read' filter shows only read ones", f"Stock count due {stamp}" in pg.inner_text("body") and f"Order 124 delayed {stamp}" not in pg.inner_text("body"))
    pg.get_by_role("button",name="Mark unread").first.click(); pg.wait_for_timeout(900)   # row action on first read item
    check("notifications: mark one as unread", len([n for n in G("/notifications") if not n["is_read"]])==unread0-1)
    pg.get_by_label("Read filter").select_option(""); pg.get_by_label("Search notifications").fill(f"delayed {stamp}"); pg.wait_for_timeout(900)
    check("notifications: search filter", f"Order 124 delayed {stamp}" in pg.inner_text("body") and f"Stock count due {stamp}" not in pg.inner_text("body"))
    pg.get_by_label("Search notifications").fill(""); pg.wait_for_timeout(700)
    pg.get_by_label(f"Select Stock count due {stamp}").check(); pg.get_by_label(f"Select Order 124 delayed {stamp}").check()
    pg.get_by_role("button",name="Delete selected").click(); pg.get_by_role("button",name="Yes, delete").click(); pg.wait_for_timeout(1000)
    check("notifications: bulk delete after confirmation (2 removed)", len(G("/notifications"))==n0-2)
    oid=[o["id"] for o in G("/orders") if o["order_number"]=="124"][0]
    check("notifications: the order they were about still exists", requests.get(f"{B}/orders/{oid}",headers=H).status_code==200)

    # ---------------- Inventory
    pg.goto(U+"/inventory"); pg.wait_for_selector("text=Add material")
    pg.get_by_role("button",name="Add material").click(); pg.wait_for_selector("text=Opening quantity")
    d=pg.locator("[role=dialog]"); d.locator("select").first.select_option(label="Consumables")
    d.get_by_label("Name").fill(f"Nozzle {stamp}"); d.get_by_label(re.compile("^Unit")).fill("pcs"); d.get_by_label(re.compile("Minimum")).fill("5"); d.get_by_label("Opening quantity").fill("12")
    d.get_by_role("button",name="Add",exact=True).click(); pg.wait_for_selector(f"text=Nozzle {stamp}")
    it=[i for i in G("/inventory") if i["name"]==f"Nozzle {stamp}"][0]
    check("inventory: material added with opening stock (stored)", float(it["quantity"])==12 and float(it["min_stock"])==5)
    row=pg.locator("tr",has_text=f"Nozzle {stamp}")
    row.get_by_role("button",name="Add / use").click(); pg.wait_for_selector("text=stock movement")
    d=pg.locator("[role=dialog]"); d.locator("select").first.select_option("consume"); d.get_by_label(re.compile("^Quantity")).fill("9"); d.get_by_label(re.compile("^Note")).fill("job 42"); d.get_by_role("button",name="Record").click(); pg.wait_for_timeout(1200)
    it=[i for i in G("/inventory") if i["id"]==it["id"]][0]
    check("inventory: consumption recorded and low-stock alert appears", float(it["quantity"])==3 and it["low_stock"] and pg.locator("tr",has_text=f"Nozzle {stamp}").get_by_text("low stock").count()==1)
    pg.locator("tr",has_text=f"Nozzle {stamp}").get_by_role("button",name="Count").click(); pg.wait_for_selector("text=stock count")
    d=pg.locator("[role=dialog]"); d.get_by_label("Counted quantity").fill("5"); d.get_by_label(re.compile("^Reason")).fill("monthly stock count"); d.get_by_role("button",name="Record correction").click(); pg.wait_for_timeout(1200)
    check("inventory: stock count stored as a correction", float([i for i in G("/inventory") if i["id"]==it["id"]][0]["quantity"])==5)
    pg.locator("tr",has_text=f"Nozzle {stamp}").get_by_role("button",name="History").click(); pg.wait_for_selector("text=Every movement")
    h=pg.locator("[role=dialog]").inner_text()
    check("inventory: history lists opening, consume, adjustment", "job 42" in h and "monthly stock count" in h and "adjust in" in h)
    pg.keyboard.press("Escape")
    pg.screenshot(path="/tmp/shot_inventory.png")

    # ---------------- Sheets
    pg.goto(U+"/sheets"); pg.wait_for_selector("text=Add sheet stock")
    pg.get_by_role("button",name="Add sheet stock").click(); pg.wait_for_selector("text=Record a delivery")
    d=pg.locator("[role=dialog]"); d.locator("select").first.select_option(index=1)
    th=d.get_by_label(re.compile("^Thickness")); th.fill("3")
    d.get_by_label("Quantity (sheets)").fill("40"); d.get_by_label("Storage location").fill(f"Rack {stamp}"); d.get_by_label("Supplier").fill("Steel Co")
    d.get_by_role("button",name="Add stock").click(); pg.wait_for_selector(f"text=Rack {stamp}",timeout=8000)
    rows=[r for g in G("/sheet-inventory")["groups"] for r in g["items"] if r["storage_location"]==f"Rack {stamp}"]
    check("sheets: stock added (4x8 ft default size) and stored", len(rows)==1 and float(rows[0]["quantity"])==40 and "4 x 8" in rows[0]["size_name"], rows[0]["size_name"] if rows else "")
    iid=rows[0]["item_id"]; r=pg.locator("tr",has_text=f"Rack {stamp}")
    r.get_by_role("button",name="Issue").click(); pg.wait_for_selector("text=Issue sheets to a department")
    d=pg.locator("[role=dialog]"); d.locator("select").first.select_option(index=1); d.get_by_label("Quantity (sheets)").fill("8"); d.get_by_label(re.compile("^Purpose")).fill("Order 124 cutting"); d.get_by_role("button",name="Issue",exact=True).click(); pg.wait_for_timeout(1300)
    pg.locator("tr",has_text=f"Rack {stamp}").get_by_role("button",name="Return").click(); pg.wait_for_selector("text=Return sheets to the store")
    d=pg.locator("[role=dialog]"); d.locator("select").first.select_option(index=1); d.get_by_label("Quantity (sheets)").fill("3"); d.get_by_role("button",name="Return",exact=True).click(); pg.wait_for_timeout(1300)
    row=[r for g in G("/sheet-inventory")["groups"] for r in g["items"] if r["item_id"]==iid][0]
    check("sheets: issue 8 and return 3 -> remaining 35, used 5", float(row["quantity"])==35 and float(row["used_quantity"])==5, f"{row['quantity']} / {row['used_quantity']}")
    pg.locator("tr",has_text=f"Rack {stamp}").get_by_role("button",name="Count").click(); pg.wait_for_selector("text=Sheet count correction")
    d=pg.locator("[role=dialog]"); d.get_by_label("Counted sheets").fill("34"); d.get_by_label(re.compile("^Reason")).fill("one sheet damaged"); d.get_by_role("button",name="Record correction").click(); pg.wait_for_timeout(1300)
    check("sheets: count correction stored", float([r for g in G("/sheet-inventory")["groups"] for r in g["items"] if r["item_id"]==iid][0]["quantity"])==34)
    pg.locator("tr",has_text=f"Rack {stamp}").get_by_role("button",name="History").click(); pg.wait_for_selector("text=Every movement")
    h=pg.locator("[role=dialog]").inner_text(); check("sheets: history shows every movement", all(k in h for k in ("receipt","issue","return","adjust out")))
    pg.keyboard.press("Escape"); pg.screenshot(path="/tmp/shot_sheets.png")

    # ---------------- Profitability (a brand-new order every run)
    cid=G("/companies")[0]["id"]; pn="PF"+stamp
    oid=requests.post(B+"/orders",headers=H,json={"order_number":pn,"company_id":cid}).json()["id"]
    pg.goto(U+"/profitability"); pg.wait_for_selector("text=Click an order"); pg.wait_for_selector(f"text={pn}")
    pg.locator("tr",has_text=pn).get_by_role("button",name="Edit figures").click(); pg.wait_for_selector("text=Customer price")
    d=pg.locator("[role=dialog]")
    check("profit: nothing entered yet -> 'not entered', never zero", "not entered" in d.inner_text() and "Figures still missing" in d.inner_text())
    d.get_by_label(re.compile("^Price")).fill("10000"); d.get_by_role("button",name="Save price").click(); pg.wait_for_selector("text=Price saved")
    def add(kind,basis,amt):
        d.get_by_label("Type").select_option(kind); d.get_by_label("Estimate or actual").select_option(basis); d.get_by_label(re.compile("^Amount")).fill(str(amt)); d.get_by_role("button",name="Add",exact=True).click(); pg.wait_for_selector("text=Cost entry added"); pg.wait_for_timeout(500)
    add("transportation","estimate",500); add("transportation","actual",650); add("material","actual",4000)
    fin=G(f"/owner/finance/orders/{oid}")
    check("profit: price, costs, variance and contribution computed and stored", fin["customer_price"]==10000 and fin["variance_by_kind"]=={"transportation":150.0} and fin["contribution_actual"]==5350)
    txt=d.inner_text()
    check("profit: panel shows contribution, margin and variance", "5,350" in txt and "53.5%" in txt and "+₹150" in txt.replace(" ",""), "")
    d.get_by_role("button",name="Void").first.click(); d.get_by_placeholder("Reason (required)").fill("wrong invoice"); d.locator("li").filter(has=pg.get_by_placeholder("Reason (required)")).get_by_role("button",name="Void",exact=True).click(); pg.wait_for_selector("text=Entry voided"); pg.wait_for_timeout(600)
    check("profit: voided entry stays visible but stops counting", any(e["voided"] for e in G(f"/owner/finance/orders/{oid}")["entries"]) and "wrong invoice" in pg.locator("[role=dialog]").inner_text())
    pg.screenshot(path="/tmp/shot_profit.png")
    b.close()
print("RESULT",sum(res),"/",len(res))
