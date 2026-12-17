import re, requests
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"s"}).json()["access_token"]; H={"Authorization":"Bearer "+t}
G=lambda p,**k: requests.get(B+p,headers=H,**k).json()
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={"width":1500,"height":1000}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill("mjs"); pg.get_by_label(re.compile("pass",re.I)).first.fill("Owner@12345!")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=Dashboard",timeout=15000)
    pg.goto(U+"/quality"); pg.wait_for_selector("text=Anomalies")
    n0=len(G("/anomalies")); pg.wait_for_timeout(1200)
    check("anomalies listed (open)", n0>0 and pg.locator("ul li").count()==n0, f"{n0}")
    pg.get_by_role("button",name="Mark reviewed").first.click(); d=pg.locator("[role=dialog]"); d.get_by_label(re.compile("^Note")).fill("checked with operator"); d.get_by_role("button",name="Mark reviewed").click(); pg.wait_for_timeout(1500)
    check("anomaly reviewed with a note (stored)", len(G("/anomalies"))==n0-1 and any(a.get("review_note")=="checked with operator" for a in G("/anomalies",params={"status":"reviewed"})))
    pg.get_by_role("button",name="Dismiss").first.click(); d=pg.locator("[role=dialog]")
    check("dismiss needs a note (button disabled until typed)", d.get_by_role("button",name="Dismiss").is_disabled())
    d.get_by_label(re.compile("^Note")).fill("duplicate of another"); d.get_by_role("button",name="Dismiss").click(); pg.wait_for_timeout(1500)
    check("anomaly dismissed (stored)", len(G("/anomalies",params={"status":"dismissed"}))>=1)
    pg.get_by_role("tab",name="Rework").click() if pg.get_by_role("tab",name="Rework").count() else pg.get_by_text("Rework",exact=True).first.click(); pg.wait_for_timeout(900)
    check("rework tab loads (no 404)", "Request failed" not in pg.inner_text("body"))
    pg.get_by_text("Corrections",exact=True).first.click(); pg.wait_for_timeout(900)
    RT=requests.post(B+"/auth/login",json={"username":"rajesh","password":"Passw0rd!x","device_name":"s"}).json()["access_token"]
    task=[t for t in requests.get(B+"/tasks/mine",headers={"Authorization":"Bearer "+RT}).json() if t["status"] in ("in_progress","partially_completed","assigned","not_started") and t.get("pending_qty",0)>0][0]["task_id"]
    fresh=requests.post(f"{B}/tasks/{task}/progress",headers={"Authorization":"Bearer "+RT},json={"completed":1}); assert fresh.status_code==200, fresh.text
    pg.get_by_role("button",name="Request a correction").click(); d=pg.locator("[role=dialog]")
    d.get_by_label("Task number").fill(str(task)); pg.wait_for_timeout(1800)
    d.get_by_label("Which update?").select_option(index=len(d.get_by_label("Which update?").locator("option").all())-1)
    d.get_by_label("Should be: done").fill("0"); d.get_by_label("Should be: rejected").fill("0"); d.get_by_label("What kind of mistake?").select_option("incorrect_quantity"); d.get_by_label(re.compile("^Reason")).fill("entered by mistake, nothing was cut")
    d.get_by_role("button",name="Submit correction").click(); pg.wait_for_selector("text=approved straight away",timeout=8000)
    mine=[c for c in G("/corrections") if c["reason"].startswith("entered by mistake, nothing was cut")]
    check("manager's correction is approved immediately and says so", len(mine)==1 and mine[0]["status"]=="approved" and mine[0]["reversal_log_id"])
    # an EMPLOYEE's request waits for a decision
    ET=requests.post(B+"/auth/login",json={"username":"rajesh","password":"Passw0rd!x","device_name":"s"}).json()["access_token"]
    requests.post(f"{B}/tasks/{task}/progress",headers={"Authorization":"Bearer "+ET},json={"completed":1})
    el=[l for l in requests.get(f"{B}/tasks/{task}/logs",headers=H).json() if l["employee"]=="Rajesh" and l["completed"]>0][-1]
    r=requests.post(B+"/corrections",headers={"Authorization":"Bearer "+ET},json={"production_log_id":el["id"],"corrected_completed":max(el["completed"]-1,0),"corrected_rejected":0,"reason":"typed one too many","error_class":"incorrect_quantity"})
    check("employee's request is created as pending", r.status_code==201 and r.json()["status"]=="pending", str(r.status_code))
    pg.get_by_label("Correction status").select_option("pending"); pg.wait_for_selector("text=typed one too many",timeout=8000)
    pg.get_by_role("button",name="Reject").first.click(); d=pg.locator("[role=dialog]")
    check("rejecting needs a note", d.get_by_role("button",name="Reject").is_disabled())
    d.get_by_label(re.compile("^Note")).fill("count was right"); d.get_by_role("button",name="Reject").click(); pg.wait_for_timeout(1500)
    rj=G("/corrections",params={"status":"rejected"}); check("rejected with decision note, no reversal", len(rj)>=1 and rj[0]["decision_note"]=="count was right" and not rj[0]["reversal_log_id"])
    pg.screenshot(path="/tmp/shot_quality.png"); b.close()
print("RESULT",sum(res),"/",len(res))
