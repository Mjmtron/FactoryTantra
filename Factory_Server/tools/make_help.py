"""Generates the shared Help Centre JSON (app/help/content). Edit THIS file or the JSON; both apps read the JSON through /help.
verification: 'tested' = exercised by the V4.0 automated tests / live server; 'source-reviewed' = described from the code, not run on a device here."""
import json, pathlib, sys
OUT = pathlib.Path(sys.argv[1])
V = "4.0.0"
G = []
def g(id, title, description, roles, module, steps, related=(), tags=(), errors=(), tutorial=None, verification="tested"):
    G.append(dict(id=id, title=title, description=description, roles=list(roles), module=module, version=V, tags=list(tags), errors=list(errors),
                  related=list(related), tutorial=tutorial, verification=verification, steps=[dict(title=a, body=b) for a, b in steps]))

# ------------------------------------------------------------------------------------------------ OWNER
g("owner-guide", "Owner Guide: start here", "What the owner can see and do, on the desktop and on the phone.", ["owner"], "overview", [
  ("What you can do", "As the owner you can see the whole business: orders, production, people, stock, money and the audit trail. You are **not** a production worker: you have no tasks, no XP and no task preferences."),
  ("Where to look first", "- **Dashboard**: open orders, orders on time, delayed orders, bottlenecks, utilisation.\n- **Orders**: every order and its progress.\n- **Profitability**: actual cost against price (owner-only finance permission).\n- **Reports** and **Audit Logs**: detail and history."),
  ("Desktop and phone", "On a computer open the address your developer gave you in Chrome or Edge, and sign in. On the phone use the Factory Tantra app. Both show the same data because they use the same server."),
  ("Remote access", "From outside the factory your computer or phone must be connected to Tailscale. Tailscale only gets you to the server; you still sign in with your own Factory Tantra login."),
], ["owner-dashboard", "owner-remote-access"], ["owner", "overview"])
g("owner-dashboard", "Dashboard and business analytics", "How to read the Dashboard.", ["owner", "admin"], "dashboard", [
  ("Open it", "Choose **Dashboard** in the left menu. It loads live data from the server."),
  ("Orders on time and delayed orders", "**Orders on time** compares the date of the last production entry with the promised delivery date, over the last 180 days. Until orders have finished it shows *no data yet*; this is correct, not an error. **Delayed orders** lists orders already late."),
  ("Production bottlenecks", "The bar chart shows pieces still waiting in each process. A tall bar means work is piling up there. *Days to clear backlog* needs about three days of recorded output; before that you see *insufficient history*."),
  ("Employee and machine utilisation", "These are relative indicators calculated from standard minutes of good output against an assumed 480-minute day. They are not a time clock, and they appear only when there is enough production history."),
  ("Below minimum stock", "Counts inventory items under their minimum. Open **Inventory** to see which ones."),
], ["owner-profitability", "owner-reports"], ["dashboard", "analytics", "bottleneck", "utilisation", "on time"], tutorial="first-login")
g("owner-profitability", "Profitability", "Actual versus estimated cost and profit by order (owner finance permission).", ["owner"], "finance", [
  ("Who can see it", "Only accounts with the finance permission. Administrators and developers do **not** see prices or costs."),
  ("Reading it", "Open **Profitability**. Orders that have a price and recorded costs show their result. Orders without a price are not guessed: enter the price and costs on the order's finance record first."),
], ["owner-dashboard"], ["profit", "cost", "price", "finance"])
g("owner-reports", "Reports", "Choosing and exporting reports.", ["owner", "admin"], "reports", [
  ("Open a report", "Go to **Reports** and choose one from the list, for example *delayed orders*, *material shortages*, *rejection report* or *employee performance*."),
  ("Search, sort and export", "Every table can be searched and sorted. Use the **CSV** button to download the rows for a spreadsheet."),
], ["owner-dashboard"], ["report", "csv", "export"])
g("owner-notifications", "Notifications", "Messages from the system and from your team.", ["all"], "notifications", [
  ("Read them", "Open **Notifications**. Unread messages are shown first; use **Mark all read** to clear the count."),
], [], ["notification", "alert"])
g("owner-audit", "Audit Logs", "Who did what and when.", ["owner"], "audit", [
  ("What is recorded", "Sign-ins, account changes (deactivate, archive, delete), imports, drawing links, backups and developer actions are written to the audit log."),
  ("Find an entry", "Type part of an action name, for example `user.delete`, in the filter box."),
], [], ["audit", "log", "history"])
g("owner-settings", "Settings and password", "Theme, password and automatic assignment.", ["all"], "settings", [
  ("Change your password", "Open **Settings**, enter the current and a new password (at least 8 characters). Developer accounts need 12 or more with letters and digits."),
  ("Light or dark theme", "Use the sun/moon button at the top right or **Settings**."),
], [], ["password", "theme", "dark mode"])
g("owner-remote-access", "Opening Factory Tantra from outside the factory", "Tailscale and sign-in explained.", ["owner", "admin", "developer"], "network", [
  ("Install Tailscale once", "Install Tailscale on your computer or phone and sign in to the same Tailscale account (tailnet) as the factory server."),
  ("Open the address", "In Chrome or Edge open the address your developer gave you (the server's Tailscale name or IP, followed by `/desktop/`). You do not install anything else."),
  ("Two separate locks", "**Tailscale** decides whether your device can reach the server. **Your Factory Tantra login** decides what you may see. A device on Tailscale is never signed in automatically."),
  ("If it does not open", "Check that Tailscale shows *Connected* on your device, that the factory computer is switched on and online, then try again. If it still fails tell the developer: the server may be off."),
], ["developer-guide"], ["tailscale", "remote", "vpn", "cannot connect"], ["Cannot reach the server"])

# ------------------------------------------------------------------------------------------------ ADMIN
g("admin-guide", "Admin Guide: start here", "The administrator's daily work in one page.", ["admin", "owner"], "overview", [
  ("Your menu", "Orders, Excel Import, Production Workflow, Employees, Inventory, Sheet Management, Machines, Quality Control, Drawing Vault, QR Labels, Reports. What you see depends on your permissions."),
  ("A normal day", "1. Check **Notifications** and the **Dashboard**.\n2. Import or create new orders.\n3. Make sure every part has a drawing (**Drawing Vault**).\n4. Watch **Production Workflow** and **Quality Control**.\n5. Keep **Inventory** up to date."),
], ["admin-orders", "admin-excel-import", "admin-drawing-vault"], ["admin", "overview"])
g("admin-orders", "Creating and managing orders", "Orders, products and parts.", ["admin", "owner"], "orders", [
  ("Structure", "An **order** belongs to a company and contains **products**; each product contains **parts** (components) with material, thickness, size and required quantity. Production steps are created per part."),
  ("Create an order", "Open **Orders**, choose **New order**, pick the company, enter the order number, due date and priority (1 is most urgent). Parts are normally added by **Excel Import**."),
  ("Open an order", "Click a row. You see progress, pieces done, bending parts and the parts table. If you manage drawings, each part also shows its drawing state."),
  ("Archive", "Finished orders can be archived from Storage Management; tick **Archived** in the list to see them."),
], ["admin-excel-import", "admin-drawing-vault", "admin-qr-labels"], ["order", "product", "component", "part"], tutorial="first-order")
g("admin-excel-import", "Importing orders from Excel", "Preparing a spreadsheet, previewing it and committing safely.", ["admin", "owner"], "excel", [
  ("Prepare", "Use **Download template** or your customer's sheet. One row per part. Accepted files: .xlsx, .xls, .csv up to 10 MB. Columns such as drawing number, part number, name, material, thickness, size, quantity are recognised automatically."),
  ("Choose the file", "Open **Excel Import** and choose the file. The system reads the header row and proposes a column mapping. Unrecognised required columns are listed so you can fix the sheet."),
  ("Company, order number, bending column", "Pick the company and check the order number. If the sheet has a column that says whether a part needs bending, it is detected; when several columns could be the one, pick the right one from the list."),
  ("Preview: nothing is saved yet", "Press **Preview changes**. Every row is classified (new, update, unchanged, duplicate, error) and shows how bending was read. If any row has an error the whole import is blocked: an import is all-or-nothing. Fix the sheet and preview again. Rows that need a decision show a drop-down."),
  ("Commit or reject", "Choose a decision for each flagged row, then **Commit import**. The whole import is applied in one step: all or nothing. **Reject** discards the preview and changes nothing. Re-importing the same sheet does not create duplicate orders: it shows as *unchanged*."),
  ("History", "The list at the bottom of the page shows every import with its status."),
], ["admin-orders"], ["excel", "import", "bending", "xlsx", "duplicate"], ["Import file larger than 10 MB", "mapping/options must be JSON"], tutorial="first-excel-import")
g("admin-workflow", "Production workflow and assigning work", "Seeing every step and who has it.", ["admin", "owner"], "workflow", [
  ("The board", "**Production Workflow** shows all process steps by status: not started, assigned, in progress, on hold, blocked, completed."),
  ("Assignment", "Work is assigned to employees, or employees claim available work in the phone app. Automatic assignment can be switched on in **Settings**; it only considers active employee accounts with room for more work. Owners and developers are never assigned work."),
  ("Bending", "Parts flagged for bending get a bending step in their route; parts that do not need it skip it."),
], ["admin-employees"], ["workflow", "assign", "task", "bending"])
g("admin-employees", "Employees: deactivate, reactivate, archive, delete", "The four employee operations and what each one does.", ["admin", "owner"], "employees", [
  ("Deactivate", "Blocks login at once, signs the person out everywhere, releases unfinished assignments and stops new ones. **All history stays.** Use this when someone leaves or is away long-term."),
  ("Reactivate", "Restores the same account with its history and role permissions. Works from the Deactivated and the Archived lists."),
  ("Archive", "Moves a deactivated account to **Archived Employees** so your main list stays tidy. Nothing is deleted; **Unarchive** puts it back."),
  ("Delete permanently", "Allowed only for an account with **no history at all** (for example one created by mistake). If production, inventory, XP, workflow or audit records exist, deletion is blocked and the screen tells you exactly why. The system never deletes history and never turns a delete into a deactivation behind your back."),
  ("Protections", "You cannot delete yourself, and the last active owner cannot be deactivated or deleted."),
], ["admin-guide"], ["employee", "deactivate", "archive", "delete", "reactivate", "leave"], ["This account has history", "You cannot delete your own account"], tutorial="first-assignment")
g("admin-departments", "Departments", "Production departments.", ["admin", "owner"], "departments", [("View", "Open **Departments** for the list of departments and their details.")], [], ["department"])
g("admin-inventory", "Inventory and material consumption", "Adding and consuming stock.", ["admin", "owner"], "inventory", [
  ("Stock list", "**Inventory** shows each item with quantity, available quantity and minimum. **Low stock** is flagged when available quantity is at or below the minimum."),
  ("Add stock", "Press **Add** on an item, enter the quantity and an optional note, then **Record**."),
  ("Consume stock", "Press **Consume**, enter the quantity used and a note. Every movement is kept in the item's history; stock never changes without a record."),
], ["admin-sheets"], ["inventory", "stock", "consume", "material"], tutorial="first-inventory-transaction")
g("admin-sheets", "Sheet management", "Sheet stock by material, thickness and size.", ["admin", "owner"], "sheets", [("View", "**Sheet Management** lists sheet stock. Issues and returns of sheets are recorded from the phone app and appear here.")], ["admin-inventory"], ["sheet", "plate", "thickness"])
g("admin-machines", "Machines", "Machine status and faults.", ["admin", "owner"], "machines", [("View", "**Machines** lists every machine with its status. Faults, status changes and maintenance recorded in the system appear in the machine history.")], [], ["machine", "fault", "maintenance"])
g("admin-quality", "Quality control", "Anomalies, rework and corrections.", ["admin", "owner"], "quality", [
  ("Three lists", "**Anomalies** are unusual entries the system flagged for review. **Rework** shows pieces sent back. **Corrections** are requested changes to production entries."),
  ("Reviewing", "Review and decide on items in the phone app or via the API; this desktop screen shows what is open."),
], [], ["quality", "rework", "rejection", "anomaly"])
g("admin-drawing-vault", "Drawing Vault: register and scan the drawing folder", "Index the factory computer's reference PDFs without uploading each one.", ["admin", "owner"], "drawings", [
  ("How drawings are organised", "Keep one root folder such as `D:\\Factory Tantra\\Ref PDF`, with sub-folders like Company / Product / Variant containing the PDFs. Actual names and depth can vary."),
  ("Approved roots (set once by the owner or developer)", "Browsing is limited to folders listed in `DRAWING_ALLOWED_ROOTS` in the server's `.env` file. Without it the **Browse Drawing Library** button explains that browsing is disabled."),
  ("Register the root", "Open **Drawing Vault**, choose **Browse Drawing Library**, move into your root folder and press **Register this folder & scan**. All PDFs below it are indexed recursively. You never register each company or product folder."),
  ("Scan now and read the status", "**Scan now** rescans immediately; the server also scans on its own schedule. The cards show last scan, PDFs indexed, new, modified, moved/renamed, missing, duplicates, unmatched drawings and scan errors."),
  ("Aliases", "On the **Aliases** tab teach the system that different spellings mean the same company, product or variant (for example *ABC Ind.* means *ABC Industries*). The list *Folder names found in the library* shows which names are not mapped yet. Removing an alias affects only future matching."),
  ("Matching and approval", "A drawing is linked automatically only when there is one exact, unambiguous match. When several drawings match, or a drawing sits in a different company's folder, the part shows **choose** and you press **Review** to compare candidates (company, product, variant, drawing number, revision, folder, PDF preview) and **Link this drawing** yourself. Uncertain matches are never linked automatically."),
  ("Changed drawings", "If a PDF changes after approval it is flagged for review; an approved drawing is never silently replaced."),
  ("Workers", "Workers open drawings through the app's authenticated viewer; they never see server file paths."),
], ["admin-orders"], ["drawing", "pdf", "folder", "vault", "alias", "scan"], ["Folder browsing is disabled until the owner sets DRAWING_ALLOWED_ROOTS", "outside the approved drawing folders"], tutorial="first-drawing-folder")
g("admin-qr-labels", "QR labels", "Printing labels that workers scan.", ["admin", "owner"], "labels", [
  ("Generate", "Open **QR Labels**, choose an order and press **Generate label PDF**. Print it and attach labels to the parts."),
  ("Use", "Workers scan a label in the phone app to open that part's task and drawing."),
], ["admin-orders"], ["qr", "label", "scan", "print"])
g("admin-storage", "Storage management and backups", "Disk space, backups and clean-up.", ["admin", "owner"], "storage", [("View", "**Storage Management** shows disk use and the list of backups. Keep at least one recent verified backup; ask the developer if the list is empty or old.")], ["developer-backup"], ["storage", "backup", "disk"])
g("admin-troubleshooting", "Troubleshooting common operational problems", "Quick answers.", ["admin", "owner"], "help", [
  ("A part shows no drawing", "Open the order, look at the part's drawing state. *no_drawing_found*: the PDF is not in the library or its name does not contain the drawing number. *choose*: review candidates. *missing_on_server*: the file moved or the drive is offline."),
  ("An import row shows an error", "Read the Details column: it names the problem (missing quantity, unknown column and so on). Fix the sheet and preview again."),
  ("An employee cannot sign in", "Check **Employees**: if the account is under Deactivated or Archived, reactivate it. After repeated wrong passwords an account locks for a while."),
  ("Delete is blocked", "That is expected when the person has history. Deactivate, then archive."),
  ("The whole system is unreachable", "Tell the developer. See *Opening Factory Tantra from outside the factory*."),
], ["admin-employees", "admin-drawing-vault"], ["problem", "troubleshoot", "error", "cannot"])

# ------------------------------------------------------------------------------------------------ EMPLOYEE
g("employee-guide", "Employee Guide: start here", "Simple steps for your daily work.", ["employee"], "overview", [
  ("Your job in the app", "See the work given to you, do it, tell the app how many pieces you finished, and tell your supervisor about any problem."),
  ("Where to start", "After you sign in you land on **My Work**. Your tasks are listed there."),
], ["employee-login", "employee-my-work", "employee-offline"], ["start", "employee", "worker"], verification="source-reviewed")
g("employee-login", "Logging in", "First sign-in on the phone.", ["employee"], "login", [
  ("First time only: the server address", "The app asks for the server address once. Your supervisor or developer gives it to you. Your phone must be connected to Tailscale if you are outside the factory network."),
  ("Sign in", "Enter your username and password. If the app says the account is locked or deactivated, ask your supervisor."),
  ("Change the temporary password", "If you are asked to choose a new password, do it now."),
], ["employee-my-work"], ["login", "password", "server address"], ["Cannot reach the server"], verification="source-reviewed")
g("employee-my-work", "Finding and doing your tasks", "The task list, starting work, updating pieces and reporting problems.", ["employee"], "tasks", [
  ("Your tasks", "**My Work** lists each task with the process (for example Laser), the part, how many are done and how many are left."),
  ("Claim work", "If **Available work** is shown, **Claim** takes a task for yourself when you are allowed to."),
  ("Start", "Press **Start** when you begin. A task that cannot start yet says why (for example the earlier step is not finished)."),
  ("Update progress", "Press **Update progress**, enter the pieces finished since your last update and any rejected pieces, add a short note if useful, then **Save**. Enter only the new pieces, not the running total."),
  ("Open the drawing", "Press **Open drawing** to see the PDF for the part."),
  ("Report a problem", "Press **Report a problem**, choose quality, material, drawing, safety or other, describe it and send. Your supervisor is told."),
], ["employee-xp", "employee-offline"], ["task", "progress", "claim", "drawing", "problem"], tutorial="employee-first-task")
g("employee-qr", "Scanning QR labels", "Open a part by scanning its label.", ["employee"], "labels", [("Scan", "In the phone app use the scan screen and point the camera at the label. The part and its task open. If the label cannot be read, ask your supervisor to print it again.")], ["employee-my-work"], ["qr", "scan", "label", "camera"], verification="source-reviewed")
g("employee-xp", "XP, levels and achievements", "How your effort is recognised.", ["employee"], "xp", [
  ("XP and level", "Good finished work earns XP and raises your level. Your level and XP show on **My Work** (desktop) and in the app's profile."),
  ("Achievements and leaderboard", "Achievements are earned for milestones. The leaderboard compares XP between employees. Owners and developers do not earn XP."),
], ["employee-my-work"], ["xp", "level", "achievement", "leaderboard"], verification="source-reviewed")
g("employee-offline", "Working offline and synchronising", "What happens without a connection.", ["employee"], "offline", [
  ("It keeps working", "The phone app stores your updates on the phone when there is no connection."),
  ("Synchronising", "When the connection returns the app sends the saved updates by itself. Each update is sent only once even if the connection drops in the middle. The sync status screen shows what is waiting."),
  ("The desktop needs a connection", "The desktop web page does not work offline; use the phone app if the network is unreliable."),
], ["employee-my-work"], ["offline", "sync", "no network", "connection"], verification="source-reviewed")

# ------------------------------------------------------------------------------------------------ DEVELOPER
g("developer-guide", "Developer Guide: start here", "Maintain and diagnose the server from a phone or a computer.", ["developer"], "overview", [
  ("What the Developer role is", "A technical role. It can see health, errors, routes, database structure, network state and run controlled maintenance. It has **no** access to finance, prices or editing orders."),
  ("Safe versus destructive", "**Safe (read-only):** Overview, Error Centre, API Explorer (GET only), Database, Network, Versions, health and integrity checks, log view.\n**Controlled (confirmation + audit log):** Trigger backup, Restart backend service. Database restore is not available in the app on purpose."),
  ("Your own account", "Every developer has a personal account with a strong password. Never share a login: every privileged action is recorded under the signed-in name."),
], ["developer-console", "developer-errors", "developer-backup", "developer-restart"], ["developer", "overview"])
g("developer-console", "Developer Console: health and diagnosing problems", "The Overview, Database and Network tabs.", ["developer"], "developer", [
  ("Overview", "Shows backend and PostgreSQL status, CPU, memory, disk, server uptime, last good health check and background tasks. All values are read from the server, nothing is simulated."),
  ("Emergency diagnostics", "A list of findings with what to do: PostgreSQL unavailable, disk space warning, failing background tasks, no recent backup, recent error bursts, Tailscale disconnected, drawing folder unreachable."),
  ("Database tab", "Connection, size, table list with row counts, migration history, current schema version, last valid backup and integrity checks. It is read-only; there is no SQL console."),
  ("Network tab", "Shows Tailscale state only when the Tailscale client on the server answers. Otherwise it says *unknown* and why: it never guesses. Remember Tailscale connectivity is not the same as Factory Tantra authorisation."),
  ("If you cannot sign in at all", "Open `/status` on the server address in a browser. It answers without a login: backend *ok* and database *ok/unavailable*."),
], ["developer-errors", "developer-api-explorer", "developer-backup"], ["diagnose", "health", "tailscale", "postgres", "disk"], ["PostgreSQL unavailable", "Backend unreachable"], tutorial="developer-first-look")
g("developer-errors", "Error Centre", "Finding and reading server errors.", ["developer"], "errors", [
  ("What is recorded", "Unhandled server errors, HTTP 5xx responses, database errors, background task failures (including the drawing scan) with time, category, request ID and a diagnostic traceback."),
  ("Request ID", "Every response carries an `X-Request-ID`. A user who reports a failure can give you the ID shown on the error screen; search for it here."),
  ("Safe to read", "Passwords, tokens, secrets, e-mail and phone-like text and directory names are removed before anything is stored."),
], ["developer-console"], ["error", "traceback", "request id", "500", "exception"], ["Internal server error"])
g("developer-api-explorer", "API Explorer", "Listing routes and probing them safely.", ["developer"], "api", [
  ("Routes", "Lists every registered endpoint with methods and descriptions; type to filter."),
  ("Probe", "**Send GET** calls an endpoint as **you**. You see status code, time and a redacted preview. Endpoints your role may not use answer 403: that is the permission system working. Only GET is possible and sign-in, file and the Developer endpoints themselves cannot be probed."),
], ["developer-console"], ["api", "route", "endpoint", "403", "401"])
g("developer-backup", "Backups, verification and restore", "How backups work and how to restore.", ["developer", "owner"], "backup", [
  ("Trigger a backup", "**Maintenance > Trigger backup**: give a reason and type BACKUP. The backup is created and verified, and the action is audited."),
  ("History", "The Backup history table shows each backup, size and whether it verified."),
  ("Restore", "Restoring replaces the database, so it is done on the server computer, not through the app: stop the server, run the documented restore command with its confirmation flag (it first takes a safety backup), then start the server. Always verify the backup first. See the Backup and Restore guide in the documentation."),
], ["developer-restart"], ["backup", "restore", "verify", "recovery"])
g("developer-restart", "Restarting the backend service", "When and how.", ["developer"], "maintenance", [
  ("Before you restart", "Restarting interrupts everyone for a short time. Prefer a quiet moment. It is only enabled when the server runs as the installed Windows service (setting `ALLOW_SERVICE_RESTART=true`), because the service starts it again."),
  ("Do it", "**Maintenance > Restart backend service**, enter a reason (at least 5 characters), type RESTART, confirm. The action is audited."),
  ("If the button says disabled", "The server is not running under the service. Restart it from the server computer with `restart_server.ps1`."),
], ["developer-console"], ["restart", "service", "windows"], ["Restart is disabled"])
g("developer-versions", "Versions and updating", "What is installed and how updates work.", ["developer"], "versions", [
  ("Versions tab", "Backend, desktop frontend, database schema, installation version and last upgrade, plus app versions seen since the server started."),
  ("Updates", "There is no online update service. Updates are installed manually from a release package; the Update and Upgrade guide lists the steps (back up first)."),
], ["developer-backup"], ["version", "update", "upgrade"])
g("developer-drawing-scanner", "Drawing scanner diagnostics", "Checking the background drawing scan.", ["developer"], "drawings", [("Check", "**Maintenance > Drawing scanner** shows scan interval, the task state, each folder's last scan and error, and file counts by status. A folder error usually means the drive is offline or the service account cannot read it.")], ["developer-console"], ["scanner", "drawing", "scan error"])

# ------------------------------------------------------------------------------------------------ write
OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob("*.json"): f.unlink()
for x in G:
    (OUT / f"{x['id']}.json").write_text(json.dumps(x, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(G), "guides")
