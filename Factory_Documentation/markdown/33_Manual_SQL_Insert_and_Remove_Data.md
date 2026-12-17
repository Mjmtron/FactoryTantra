# Manual SQL: Inserting, Editing and Removing Data (Full Procedure)

Everything in this guide was run against a real Factory Tantra V2.2 database (PostgreSQL 16) before it was written down. The statements are inside
`BEGIN; ... COMMIT;` so you can check the result and still undo it.

**Golden rules**
1. **Take a backup first**: `python -m scripts.backup` (Windows: `.\scripts\backup.ps1`). If anything goes wrong, you restore it (`17_Backup_and_Restore`).
2. Prefer the app for anything that moves stock, production or orders. Use SQL for **small corrections and master data** (companies, departments, machines, job titles, typos).
3. Always work inside a **transaction** (`BEGIN;` ... check ... `COMMIT;` or `ROLLBACK;`).
4. Read first (`SELECT`), change second. Put a `WHERE` on every `UPDATE` / `DELETE`. A `DELETE` without `WHERE` deletes the whole table.
5. For bulk changes stop the server first (`Ctrl+C` in its window, or stop the service) and start it again afterwards.

---

## Part 1 - Open a database session (from the password onwards)

### 1.1 Find your database password
Open the file `.env` in the server folder (Notepad). Find the line
```
DATABASE_URL=postgresql+psycopg://tantra:YOUR_PASSWORD@localhost:5432/factory_tantra
```
The pattern is `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE`. Here **user = tantra**, **password = the text between `tantra:` and `@`**, host = localhost, port = 5432,
database = **factory_tantra**. (If you changed them during installation, use your own values.)

### 1.2 Windows - psql in a Command Prompt
1. Press **Start**, type `cmd`, press Enter.
2. Go to PostgreSQL's tools folder (adjust the number 16 to your version):
   ```
   cd "C:\Program Files\PostgreSQL\16\bin"
   ```
   (Tip: add this folder to the Windows PATH once, then `psql` works from any folder.)
3. Start the session:
   ```
   psql -h localhost -p 5432 -U tantra -d factory_tantra
   ```
4. It asks `Password for user tantra:`. **Type the password and press Enter. Nothing appears on screen while you type - that is normal.**
5. You are in when the prompt changes to `factory_tantra=>`. Check with `\conninfo` - it shows the database, user and port.
6. To leave: `\q`

### 1.3 Linux / the server mini-PC
```
PGPASSWORD='YOUR_PASSWORD' psql -h localhost -U tantra -d factory_tantra
```
or `psql -h localhost -U tantra -d factory_tantra` and type the password when asked.

### 1.4 If the password is wrong or forgotten
* `password authentication failed` -> the password differs from `.env`; copy it again exactly (no spaces).
* Forgot it entirely: as the PostgreSQL administrator (Windows: `psql -U postgres`, Linux: `sudo -u postgres psql`) run
  `ALTER USER tantra WITH PASSWORD 'new-password';` and put the same password into `.env` (`DATABASE_URL`), then restart the server.
* `connection refused` -> PostgreSQL is not running (Windows: Services -> `postgresql-x64-16` -> Start; Linux: `sudo systemctl start postgresql`).

### 1.4b pgAdmin (the point-and-click alternative)
Start pgAdmin -> right-click **Servers -> Register -> Server**. General: name `Factory`. Connection: host `localhost`, port `5432`, maintenance database `factory_tantra`,
username `tantra`, password from `.env` (tick *Save password*). Open **Databases -> factory_tantra -> Schemas -> public -> Tables**, right-click a table -> **Query Tool**, paste the
statements from this guide and press **F5**. pgAdmin runs each execution in its own transaction unless you type `BEGIN;` yourself - in the Query Tool, use the **Commit / Rollback** buttons if
you start with `BEGIN;`.

### 1.5 Everyday psql commands
| Type | Meaning |
|---|---|
| `\dt` | list all tables |
| `\d orders` | show the columns of a table (and which ones are required / `not null`) |
| `\x` | switch vertical display on/off (easier for wide rows) |
| `\q` | quit |
| `;` | every SQL statement ends with a semicolon, then Enter |
| `\i C:/path/file.sql` | run statements from a file (use forward slashes) |

---

## Part 2 - The safe working pattern (use it for every change)
```
BEGIN;                                   -- start: nothing is permanent yet
SELECT ... ;                             -- look at what you are about to change
UPDATE / INSERT / DELETE ... WHERE ... ; -- the change; psql prints "UPDATE 1" = how many rows
SELECT ... ;                             -- look again: is it what you wanted?
COMMIT;                                  -- make it permanent        (or  ROLLBACK;  to throw everything away)
```
If a statement errors, the transaction is "aborted": type `ROLLBACK;` and start again from `BEGIN;`. **The number after UPDATE / DELETE must be what you expect** (1 when you meant one row).

---

## Part 3 - Looking at data (always safe)
```
\dt
SELECT id, username, full_name, is_active FROM users ORDER BY id;
SELECT id, order_number, status, expected_delivery FROM orders ORDER BY id DESC LIMIT 20;
SELECT id, name, is_active FROM departments ORDER BY name;
SELECT id, name, category, status, is_active FROM machines ORDER BY name;
SELECT id, name, quantity, reserved_quantity, is_archived FROM inventory_items ORDER BY name;
SELECT key, value FROM app_settings;
```

---

## Part 4 - Inserting data

Columns marked *required* must be given. `id`, `created_at`, `updated_at` are filled in by the database.

### 4.1 A customer (company)
```
BEGIN;
INSERT INTO companies (name, contact_person, contact_details, address, notes, is_active)
VALUES ('Sharma Engineering', 'Mr. Sharma', '9876543210', 'Pune', '', true)
RETURNING id, name;
COMMIT;
```
### 4.2 A department
```
BEGIN;
INSERT INTO departments (name, is_active) VALUES ('Powder Coating', true) RETURNING id, name;
COMMIT;
```
### 4.3 A machine (in a department)
```
BEGIN;
INSERT INTO machines (name, category, status, department_id, is_active)
VALUES ('Press Brake 2', 'press', 'operational',
        (SELECT id FROM departments WHERE name = 'Powder Coating'), true)
RETURNING id, name;
COMMIT;
```
Machine names must be unique. `status` is normally `operational`.
### 4.4 A job title
```
BEGIN;
INSERT INTO job_titles (name, is_active) VALUES ('Painter', true) RETURNING id, name;
COMMIT;
```
To let that job title do a stage (process) use the app (Team -> Job titles) - it also triggers automatic assignment of waiting tasks, which plain SQL does not.

### 4.5 What NOT to insert by hand
* **Users**: passwords are stored hashed; create people in the app (Team -> +). To reset a password use `python -m scripts.reset_account`.
* **Stock / quantities**: the stock quantity, the reservation figures and the stock history (ledger) must stay in step; the server does that. Add stock in the app (Inventory -> item -> Add) or
  with the Excel / sheet-stock screens. Typing a number into `inventory_items.quantity` would make the totals disagree with the history.
* **Production logs, workflow history, XP awards, stock ledger**: the database forbids changing them (see Part 7).

---

## Part 5 - Editing (fixing typos)
```
BEGIN;
UPDATE companies SET name = 'Sharma Engineering Works' WHERE id = 2;           -- expect UPDATE 1
UPDATE orders    SET expected_delivery = '2026-12-31'   WHERE order_number = 'DEMO-001';
UPDATE machines  SET status = 'operational'             WHERE name = 'Bending Machine 1';
SELECT id, name FROM companies WHERE id = 2;
COMMIT;
```
Refresh the app (pull down) to see it.

---

## Part 6 - Removing data

### 6.1 Hide instead of delete (preferred - this is what the app's Remove buttons do)
| Thing | SQL |
|---|---|
| Retire a machine | `UPDATE machines SET is_active = false WHERE name = 'Press Brake 2';` |
| Bring it back | `UPDATE machines SET is_active = true WHERE name = 'Press Brake 2';` |
| Deactivate a department | `UPDATE departments SET is_active = false WHERE name = 'Powder Coating';` |
| Archive a stock item (**only if quantity = 0 and nothing reserved**) | `UPDATE inventory_items SET is_archived = true, archived_at = now() WHERE id = 7 AND quantity = 0 AND reserved_quantity = 0;` (`UPDATE 0` means it still holds stock - write it off in the app first) |

### 6.2 Delete a department or machine nothing refers to
First move people and machines out, then delete (works only when no stock history names the department):
```
BEGIN;
UPDATE employees SET department_id = NULL WHERE department_id = (SELECT id FROM departments WHERE name = 'Powder Coating');
UPDATE machines  SET department_id = NULL WHERE department_id = (SELECT id FROM departments WHERE name = 'Powder Coating');
DELETE FROM department_processes WHERE department_id = (SELECT id FROM departments WHERE name = 'Powder Coating');
DELETE FROM departments WHERE name = 'Powder Coating';                          -- expect DELETE 1
COMMIT;
```
`DELETE FROM machines WHERE name = 'Press Brake 2';` works only for a machine that no task / production record mentions; otherwise PostgreSQL answers
`violates foreign key constraint` - then retire it (6.1) instead.

### 6.3 Remove a wrong order
**Step 1 - see whether it has production** (if `production_rows` is not 0, do not delete: use 6.3b / cancel it in the app):
```
SELECT o.id, o.order_number, o.status,
       (SELECT count(*) FROM production_logs pl
          JOIN component_processes cp ON cp.id = pl.component_process_id
          JOIN components c ON c.id = cp.component_id
          JOIN suborders s ON s.id = c.suborder_id
         WHERE s.order_id = o.id) AS production_rows
FROM orders o ORDER BY o.id;
```
**6.3a Delete completely** (only possible for an order that never had production or workflow history):
```
BEGIN;
UPDATE excel_import_sessions SET order_id = NULL WHERE order_id = 2;           -- unlink import records first
DELETE FROM attachments WHERE owner_type = 'order' AND owner_id = 2;
DELETE FROM orders WHERE order_number = 'WRONG-001';                           -- expect DELETE 1
COMMIT;
```
If PostgreSQL replies `workflow_history is append-only (immutable ledger)` or `violates foreign key constraint`, the order has history: `ROLLBACK;` and use 6.3b.

**6.3b Archive it (exactly what the app's Remove does; the order number becomes free again)**
```
BEGIN;
UPDATE orders
   SET previous_status = status, original_order_number = order_number,
       order_number = left(order_number, 28) || '~removed-' || id,
       status = 'removed', removed_at = now(), removed_reason = 'removed manually in SQL'
 WHERE order_number = 'WRONG-001' AND status <> 'removed'
RETURNING id, order_number, status;                                            -- expect 1 row
COMMIT;
```
**Restore it:**
```
BEGIN;
UPDATE orders
   SET order_number = original_order_number, status = previous_status, removed_at = NULL,
       removed_reason = '', previous_status = NULL, original_order_number = NULL
 WHERE original_order_number = 'WRONG-001' AND status = 'removed'
RETURNING id, order_number, status;
COMMIT;
```
(If that number is already used by another order it fails with a duplicate-key error; rename or remove the other one first.)
Release any reserved material afterwards from the app (Inventory -> item), or simply use **Remove order** in the app, which does it for you.

### 6.4 Clear old notifications
```
BEGIN;
DELETE FROM notifications WHERE is_read AND created_at < now() - interval '7 days';
COMMIT;
```
(The server does this weekly by itself - see `32_Cleanup_Messages_and_Removals`.)

---

## Part 7 - What PostgreSQL will refuse (by design)
`production_logs`, `inventory_transactions`, `workflow_history` and `xp_awards` are **append-only**. Any `UPDATE` / `DELETE` ends with
`ERROR: <table> is append-only (immutable ledger)` and nothing changes. This protects production and stock history from accidents (and from tampering). It also means a row that
history points to cannot be deleted (`violates foreign key constraint`) - hide / archive it instead (Part 6.1). Do **not** disable these triggers.
Correct a mistake by posting a correcting entry in the app (a stock adjustment, a new production update), not by editing history.

---

## Part 8 - Finish and check
1. `COMMIT;` then `\q`.
2. If you stopped the server, start it again. In the app pull down to refresh (or sign out and in).
3. Open the thing you changed (order list, Team, Inventory) and confirm.
4. Take another backup if the change was important: `python -m scripts.backup`.

## Part 9 - If you made a mistake
* Not committed yet: `ROLLBACK;` - everything since `BEGIN;` is undone.
* Already committed: stop the server, restore the backup you took in the golden rule 1:
  `python -m scripts.restore storage/backups/tantra_YYYYMMDD_HHMMSS.zip --yes` (Windows: `.\scripts\restore.ps1 storage\backups\<file>.zip`), start the server.
* Unsure? Do not guess: copy the exact error text and ask before running anything else.
