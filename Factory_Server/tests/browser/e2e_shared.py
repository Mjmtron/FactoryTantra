import re, requests
from playwright.sync_api import sync_playwright
B="http://127.0.0.1:8000"; U="http://127.0.0.1:5173/desktop"
res=[]
def check(n,ok,x=""): res.append(ok); print(("PASS " if ok else "FAIL ")+n,x)
def login(b,user):
    c=b.new_context(viewport={"width":1500,"height":950}); pg=c.new_page(); pg.goto(U+"/")
    pg.get_by_label(re.compile("user",re.I)).first.fill(user); pg.get_by_label(re.compile("pass",re.I)).first.fill("Passw0rd!x")
    pg.get_by_role("button",name=re.compile("sign in|log in",re.I)).click(); pg.wait_for_selector("text=My Work",timeout=15000); return pg
with sync_playwright() as p:
    b=p.chromium.launch()
    r=login(b,"rajesh"); r.goto(U+"/my-work"); r.wait_for_selector("text=Department work you can take part in")
    ROW="div.flex.items-center.justify-between.rounded.border"
    row=r.locator(ROW,has_text="Laser Cutting").first
    check("rajesh sees unstarted department work with 'Take' (not shared)", row.get_by_role("button",name="Take").count()==1 and "working" not in row.inner_text())
    task=row.inner_text().split("\n")[0]; row.get_by_role("button",name="Take").click(); r.wait_for_selector("text=You took this task")
    r.get_by_role("button",name="Start").first.click(); r.wait_for_selector("text=Task started")
    r.get_by_role("button",name="Update progress").first.click(); r.get_by_label("Pieces finished now").fill("2"); r.get_by_role("button",name="Save").click(); r.wait_for_timeout(1000)
    check("rajesh logged 2 pieces", "2 of 5 done" in r.inner_text("body"), "")
    s=login(b,"suresh"); s.goto(U+"/my-work"); s.wait_for_selector("text=Department work you can take part in")
    srow=s.locator(ROW,has_text="1 working").first
    check("suresh still sees the started task, flagged shared with 1 working", srow.count()==1 and srow.get_by_role("button",name="Join").count()==1)
    srow.get_by_role("button",name="Join").click(); s.wait_for_selector("text=You joined this task")
    s.wait_for_selector('[aria-label="My tasks"] >> text=Laser Cutting', timeout=8000)
    check("suresh joined: task is now in his My tasks", s.get_by_label("My tasks").get_by_text("Laser Cutting").count()>=1)
    s.get_by_label("My tasks").get_by_role("button",name="Update progress").first.click(); s.get_by_label("Pieces finished now").fill("1"); s.get_by_role("button",name="Save").click(); s.wait_for_selector("text=3 of 5 done", timeout=8000)
    s.get_by_role("button",name=re.compile("Team")).first.click(); s.wait_for_selector("[role=dialog] >> text=Suresh", timeout=8000); s.wait_for_timeout(800)
    d=s.locator("[role=dialog]").inner_text()
    check("team dialog lists both workers with their pieces", "Rajesh" in d and "Suresh" in d, d[:200].replace("\n"," | "))
    check("activity shows both people's updates + status change", "Rajesh" in d.split("Activity")[1] and "Suresh" in d.split("Activity")[1] and "→" in d)
    check("no leave / remove option anywhere", not re.search(r"\bleave\b|\bremove\b|unassign|release",d+s.inner_text("body"),re.I))
    s.screenshot(path="/tmp/shot_team.png")
    s.locator("[role=dialog] select").select_option(label="Mahesh"); s.get_by_role("button",name="Share",exact=True).click(); s.wait_for_selector("text=Shared. They can now see")
    m=login(b,"mahesh"); m.goto(U+"/my-work"); m.wait_for_selector("text=Laser Cutting")
    check("mahesh (shared with) sees it in My tasks without joining", m.get_by_label("My tasks").get_by_text("Laser Cutting").count()>=1)
    b.close()
t=requests.post(B+"/auth/login",json={"username":"mjs","password":"Owner@12345!","device_name":"s"}).json()["access_token"]; H={"Authorization":"Bearer "+t}
ps=requests.get(f"{B}/tasks/1/participants",headers=H).json(); lg=requests.get(f"{B}/tasks/1/logs",headers=H).json()
by={p["name"]:p for p in ps}
check("API: 3 participants (Rajesh first, Suresh self-join, Mahesh shared)", sorted(by)==["Mahesh","Rajesh","Suresh"] and by["Mahesh"]["joined_via"]=="shared" and by["Rajesh"]["is_lead"])
check("API: history has both workers' entries, newest is Suresh +1", {"Rajesh","Suresh"} <= {x["employee"] for x in lg} and lg[-1]["employee"]=="Suresh" and lg[-1]["completed"]==1)
print("RESULT",sum(res),"/",len(res))
