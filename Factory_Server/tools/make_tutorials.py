import json, pathlib, sys
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob("*.json"): f.unlink()
T = {
 "first-login": ("Welcome: your first sign-in", ["all"], [("Your menu", "The menu on the left shows only what your role may use."), ("Help is always close", "Every screen has a Help button that opens the guide for that screen."), ("Theme and sign-out", "Use the buttons at the top right for light/dark theme and to sign out.")]),
 "first-order": ("Creating your first order", ["admin","owner"], [("New order", "Press New order."), ("Fill in the basics", "Choose the company, enter the order number, due date and priority."), ("Add parts", "Parts normally come from Excel Import. Open Excel Import next.")]),
 "first-excel-import": ("Your first Excel import", ["admin","owner"], [("Choose the file", "Pick your .xlsx file. The columns are recognised automatically."), ("Preview", "Press Preview changes. Nothing is saved yet."), ("Fix and decide", "Read the Details column. Any error blocks the whole import: fix the sheet and preview again. Choose a decision for flagged rows."), ("Commit", "Press Commit import to save everything in one step, or Reject to cancel.")]),
 "first-drawing-folder": ("Registering your drawing folder", ["admin","owner"], [("Browse", "Press Browse Drawing Library."), ("Pick the root", "Move into your Ref PDF folder."), ("Register and scan", "Press Register this folder & scan. All PDFs below it are indexed."), ("Aliases", "If a company has different spellings, add aliases on the Aliases tab.")]),
 "first-assignment": ("Managing your team", ["admin","owner"], [("Accounts", "Active, Deactivated and Archived Employees are separate tabs."), ("Deactivate, not delete", "Deactivating keeps all history. Permanent deletion is only possible for accounts without history."), ("Reactivate", "A deactivated person can be reactivated with the same history.")]),
 "first-inventory-transaction": ("Your first stock movement", ["admin","owner"], [("Pick an item", "Find the item in the table."), ("Add or consume", "Press Add or Consume, enter the quantity and a note."), ("Record", "Press Record. The movement is saved in the item's history.")]),
 "employee-first-task": ("Your first task", ["employee"], [("Start", "Press Start on a task when you begin."), ("Update", "Press Update progress and enter the pieces you finished now."), ("Problem?", "Press Report a problem if something is wrong.")]),
 "developer-first-look": ("Developer Console tour", ["developer"], [("Overview", "Health and emergency findings are at the top."), ("Safe tabs", "Errors, API Explorer, Database and Network are read-only."), ("Maintenance", "Backup and restart need a reason and a typed confirmation, and are audited.")]),
}
for id,(title,roles,steps) in T.items():
    (OUT/f"{id}.json").write_text(json.dumps(dict(id=id,title=title,roles=roles,version="4.0.0",steps=[dict(title=a,body=b) for a,b in steps]),indent=2)+"\n")
print(len(T),"tutorials")
