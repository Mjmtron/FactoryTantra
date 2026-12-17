# Owner Guide

For the factory owner: business overview, orders, money, reports, remote access.

> This guide is generated from the in-app Help Centre content (`app/help/content/guides`), so the app and this document always agree. Help Centre version 4.0.0.

## Contents

- [Admin Guide: start here](#admin-guide-start-here)
- [Owner Guide: start here](#owner-guide-start-here)
- [Audit Logs](#audit-logs)
- [Backups, verification and restore](#backups-verification-and-restore)
- [Creating and managing orders](#creating-and-managing-orders)
- [Dashboard and business analytics](#dashboard-and-business-analytics)
- [Departments](#departments)
- [Drawing Vault: register and scan the drawing folder](#drawing-vault-register-and-scan-the-drawing-folder)
- [Employees: deactivate, reactivate, archive, delete](#employees-deactivate-reactivate-archive-delete)
- [Importing orders from Excel](#importing-orders-from-excel)
- [Inventory and material consumption](#inventory-and-material-consumption)
- [Machines](#machines)
- [Notifications](#notifications)
- [Opening Factory Tantra from outside the factory](#opening-factory-tantra-from-outside-the-factory)
- [Production workflow and assigning work](#production-workflow-and-assigning-work)
- [Profitability](#profitability)
- [QR labels](#qr-labels)
- [Quality control](#quality-control)
- [Reports](#reports)
- [Settings and password](#settings-and-password)
- [Sheet management](#sheet-management)
- [Storage management and backups](#storage-management-and-backups)
- [Troubleshooting common operational problems](#troubleshooting-common-operational-problems)

## Admin Guide: start here

The administrator's daily work in one page.

### 1. Your menu

Orders, Excel Import, Production Workflow, Employees, Inventory, Sheet Management, Machines, Quality Control, Drawing Vault, QR Labels, Reports. What you see depends on your permissions.

### 2. A normal day

1. Check **Notifications** and the **Dashboard**.
2. Import or create new orders.
3. Make sure every part has a drawing (**Drawing Vault**).
4. Watch **Production Workflow** and **Quality Control**.
5. Keep **Inventory** up to date.

Related: Creating and managing orders, Importing orders from Excel, Drawing Vault: register and scan the drawing folder

## Owner Guide: start here

What the owner can see and do, on the desktop and on the phone.

### 1. What you can do

As the owner you can see the whole business: orders, production, people, stock, money and the audit trail. You are **not** a production worker: you have no tasks, no XP and no task preferences.

### 2. Where to look first

- **Dashboard**: open orders, orders on time, delayed orders, bottlenecks, utilisation.
- **Orders**: every order and its progress.
- **Profitability**: actual cost against price (owner-only finance permission).
- **Reports** and **Audit Logs**: detail and history.

### 3. Desktop and phone

On a computer open the address your developer gave you in Chrome or Edge, and sign in. On the phone use the Factory Tantra app. Both show the same data because they use the same server.

### 4. Remote access

From outside the factory your computer or phone must be connected to Tailscale. Tailscale only gets you to the server; you still sign in with your own Factory Tantra login.

Related: Dashboard and business analytics, Opening Factory Tantra from outside the factory

## Audit Logs

Who did what and when.

### 1. What is recorded

Sign-ins, account changes (deactivate, archive, delete), imports, drawing links, backups and developer actions are written to the audit log.

### 2. Find an entry

Type part of an action name, for example `user.delete`, in the filter box.

## Backups, verification and restore

How backups work and how to restore.

### 1. Trigger a backup

**Maintenance > Trigger backup**: give a reason and type BACKUP. The backup is created and verified, and the action is audited.

### 2. History

The Backup history table shows each backup, size and whether it verified.

### 3. Restore

Restoring replaces the database, so it is done on the server computer, not through the app: stop the server, run the documented restore command with its confirmation flag (it first takes a safety backup), then start the server. Always verify the backup first. See the Backup and Restore guide in the documentation.

## Creating and managing orders

Orders, products and parts.

### 1. Structure

An **order** belongs to a company and contains **products**; each product contains **parts** (components) with material, thickness, size and required quantity. Production steps are created per part.

### 2. Create an order

Open **Orders**, choose **New order**, pick the company, enter the order number, due date and priority (1 is most urgent). Parts are normally added by **Excel Import**.

### 3. Open an order

Click a row. You see progress, pieces done, bending parts and the parts table. If you manage drawings, each part also shows its drawing state.

### 4. Archive

Finished orders can be archived from Storage Management; tick **Archived** in the list to see them.

Related: Importing orders from Excel, Drawing Vault: register and scan the drawing folder, QR labels

## Dashboard and business analytics

How to read the Dashboard.

### 1. Open it

Choose **Dashboard** in the left menu. It loads live data from the server.

### 2. Orders on time and delayed orders

**Orders on time** compares the date of the last production entry with the promised delivery date, over the last 180 days. Until orders have finished it shows *no data yet*; this is correct, not an error. **Delayed orders** lists orders already late.

### 3. Production bottlenecks

The bar chart shows pieces still waiting in each process. A tall bar means work is piling up there. *Days to clear backlog* needs about three days of recorded output; before that you see *insufficient history*.

### 4. Employee and machine utilisation

These are relative indicators calculated from standard minutes of good output against an assumed 480-minute day. They are not a time clock, and they appear only when there is enough production history.

### 5. Below minimum stock

Counts inventory items under their minimum. Open **Inventory** to see which ones.

Related: Profitability, Reports

## Departments

Production departments.

### 1. View

Open **Departments** for the list of departments and their details.

## Drawing Vault: register and scan the drawing folder

Index the factory computer's reference PDFs without uploading each one.

### 1. How drawings are organised

Keep one root folder such as `D:\Factory Tantra\Ref PDF`, with sub-folders like Company / Product / Variant containing the PDFs. Actual names and depth can vary.

### 2. Approved roots (set once by the owner or developer)

Browsing is limited to folders listed in `DRAWING_ALLOWED_ROOTS` in the server's `.env` file. Without it the **Browse Drawing Library** button explains that browsing is disabled.

### 3. Register the root

Open **Drawing Vault**, choose **Browse Drawing Library**, move into your root folder and press **Register this folder & scan**. All PDFs below it are indexed recursively. You never register each company or product folder.

### 4. Scan now and read the status

**Scan now** rescans immediately; the server also scans on its own schedule. The cards show last scan, PDFs indexed, new, modified, moved/renamed, missing, duplicates, unmatched drawings and scan errors.

### 5. Aliases

On the **Aliases** tab teach the system that different spellings mean the same company, product or variant (for example *ABC Ind.* means *ABC Industries*). The list *Folder names found in the library* shows which names are not mapped yet. Removing an alias affects only future matching.

### 6. Matching and approval

A drawing is linked automatically only when there is one exact, unambiguous match. When several drawings match, or a drawing sits in a different company's folder, the part shows **choose** and you press **Review** to compare candidates (company, product, variant, drawing number, revision, folder, PDF preview) and **Link this drawing** yourself. Uncertain matches are never linked automatically.

### 7. Changed drawings

If a PDF changes after approval it is flagged for review; an approved drawing is never silently replaced.

### 8. Workers

Workers open drawings through the app's authenticated viewer; they never see server file paths.

Related: Creating and managing orders

## Employees: deactivate, reactivate, archive, delete

The four employee operations and what each one does.

### 1. Deactivate

Blocks login at once, signs the person out everywhere, releases unfinished assignments and stops new ones. **All history stays.** Use this when someone leaves or is away long-term.

### 2. Reactivate

Restores the same account with its history and role permissions. Works from the Deactivated and the Archived lists.

### 3. Archive

Moves a deactivated account to **Archived Employees** so your main list stays tidy. Nothing is deleted; **Unarchive** puts it back.

### 4. Delete permanently

Allowed only for an account with **no history at all** (for example one created by mistake). If production, inventory, XP, workflow or audit records exist, deletion is blocked and the screen tells you exactly why. The system never deletes history and never turns a delete into a deactivation behind your back.

### 5. Protections

You cannot delete yourself, and the last active owner cannot be deactivated or deleted.

Related: Admin Guide: start here

## Importing orders from Excel

Preparing a spreadsheet, previewing it and committing safely.

### 1. Prepare

Use **Download template** or your customer's sheet. One row per part. Accepted files: .xlsx, .xls, .csv up to 10 MB. Columns such as drawing number, part number, name, material, thickness, size, quantity are recognised automatically.

### 2. Choose the file

Open **Excel Import** and choose the file. The system reads the header row and proposes a column mapping. Unrecognised required columns are listed so you can fix the sheet.

### 3. Company, order number, bending column

Pick the company and check the order number. If the sheet has a column that says whether a part needs bending, it is detected; when several columns could be the one, pick the right one from the list.

### 4. Preview: nothing is saved yet

Press **Preview changes**. Every row is classified (new, update, unchanged, duplicate, error) and shows how bending was read. If any row has an error the whole import is blocked: an import is all-or-nothing. Fix the sheet and preview again. Rows that need a decision show a drop-down.

### 5. Commit or reject

Choose a decision for each flagged row, then **Commit import**. The whole import is applied in one step: all or nothing. **Reject** discards the preview and changes nothing. Re-importing the same sheet does not create duplicate orders: it shows as *unchanged*.

### 6. History

The list at the bottom of the page shows every import with its status.

Related: Creating and managing orders

## Inventory and material consumption

Adding and consuming stock.

### 1. Stock list

**Inventory** shows each item with quantity, available quantity and minimum. **Low stock** is flagged when available quantity is at or below the minimum.

### 2. Add stock

Press **Add** on an item, enter the quantity and an optional note, then **Record**.

### 3. Consume stock

Press **Consume**, enter the quantity used and a note. Every movement is kept in the item's history; stock never changes without a record.

Related: Sheet management

## Machines

Machine status and faults.

### 1. View

**Machines** lists every machine with its status. Faults, status changes and maintenance recorded in the system appear in the machine history.

## Notifications

Messages from the system and from your team.

### 1. Read them

Open **Notifications**. Unread messages are shown first; use **Mark all read** to clear the count.

## Opening Factory Tantra from outside the factory

Tailscale and sign-in explained.

### 1. Install Tailscale once

Install Tailscale on your computer or phone and sign in to the same Tailscale account (tailnet) as the factory server.

### 2. Open the address

In Chrome or Edge open the address your developer gave you (the server's Tailscale name or IP, followed by `/desktop/`). You do not install anything else.

### 3. Two separate locks

**Tailscale** decides whether your device can reach the server. **Your Factory Tantra login** decides what you may see. A device on Tailscale is never signed in automatically.

### 4. If it does not open

Check that Tailscale shows *Connected* on your device, that the factory computer is switched on and online, then try again. If it still fails tell the developer: the server may be off.

## Production workflow and assigning work

Seeing every step and who has it.

### 1. The board

**Production Workflow** shows all process steps by status: not started, assigned, in progress, on hold, blocked, completed.

### 2. Assignment

Work is assigned to employees, or employees claim available work in the phone app. Automatic assignment can be switched on in **Settings**; it only considers active employee accounts with room for more work. Owners and developers are never assigned work.

### 3. Bending

Parts flagged for bending get a bending step in their route; parts that do not need it skip it.

Related: Employees: deactivate, reactivate, archive, delete

## Profitability

Actual versus estimated cost and profit by order (owner finance permission).

### 1. Who can see it

Only accounts with the finance permission. Administrators and developers do **not** see prices or costs.

### 2. Reading it

Open **Profitability**. Orders that have a price and recorded costs show their result. Orders without a price are not guessed: enter the price and costs on the order's finance record first.

Related: Dashboard and business analytics

## QR labels

Printing labels that workers scan.

### 1. Generate

Open **QR Labels**, choose an order and press **Generate label PDF**. Print it and attach labels to the parts.

### 2. Use

Workers scan a label in the phone app to open that part's task and drawing.

Related: Creating and managing orders

## Quality control

Anomalies, rework and corrections.

### 1. Three lists

**Anomalies** are unusual entries the system flagged for review. **Rework** shows pieces sent back. **Corrections** are requested changes to production entries.

### 2. Reviewing

Review and decide on items in the phone app or via the API; this desktop screen shows what is open.

## Reports

Choosing and exporting reports.

### 1. Open a report

Go to **Reports** and choose one from the list, for example *delayed orders*, *material shortages*, *rejection report* or *employee performance*.

### 2. Search, sort and export

Every table can be searched and sorted. Use the **CSV** button to download the rows for a spreadsheet.

Related: Dashboard and business analytics

## Settings and password

Theme, password and automatic assignment.

### 1. Change your password

Open **Settings**, enter the current and a new password (at least 8 characters). Developer accounts need 12 or more with letters and digits.

### 2. Light or dark theme

Use the sun/moon button at the top right or **Settings**.

## Sheet management

Sheet stock by material, thickness and size.

### 1. View

**Sheet Management** lists sheet stock. Issues and returns of sheets are recorded from the phone app and appear here.

Related: Inventory and material consumption

## Storage management and backups

Disk space, backups and clean-up.

### 1. View

**Storage Management** shows disk use and the list of backups. Keep at least one recent verified backup; ask the developer if the list is empty or old.

Related: Backups, verification and restore

## Troubleshooting common operational problems

Quick answers.

### 1. A part shows no drawing

Open the order, look at the part's drawing state. *no_drawing_found*: the PDF is not in the library or its name does not contain the drawing number. *choose*: review candidates. *missing_on_server*: the file moved or the drive is offline.

### 2. An import row shows an error

Read the Details column: it names the problem (missing quantity, unknown column and so on). Fix the sheet and preview again.

### 3. An employee cannot sign in

Check **Employees**: if the account is under Deactivated or Archived, reactivate it. After repeated wrong passwords an account locks for a while.

### 4. Delete is blocked

That is expected when the person has history. Deactivate, then archive.

### 5. The whole system is unreachable

Tell the developer. See *Opening Factory Tantra from outside the factory*.

Related: Employees: deactivate, reactivate, archive, delete, Drawing Vault: register and scan the drawing folder


---
## V4.1 for the owner
* **Roles & Permissions:** decide what Admin and Employee may do. Owner-only modules need an explicit confirmation to grant. Changes are applied at once and audited.
* **Profitability:** click an order, enter the customer price and costs (estimate or actual, by type), void wrong entries with a reason. "Not entered" is never treated as zero. See [Profitability](../03_Feature_Guides/Profitability.md).
* **Audit Logs:** partial, case-insensitive search with user, category and date filters.
* **XP:** the daily cap now carries excess XP forward (`cap_mode`); an order cancelled part-way pays the completed share; see [Shared Work and XP](../03_Feature_Guides/Shared_Work_and_XP.md).
* **Decisions the developer made for you** (change them if you disagree): XP split stays proportional to good pieces logged, with a minimum share for anyone who worked; cap carry-over on; cancelled orders paid by completed/ordered pieces; Admin keeps every permission it had except the owner-only ones. All are listed in the [Implementation Report](../08_Reports/V4_1_Implementation_Report.md).
