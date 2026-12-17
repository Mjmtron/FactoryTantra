# Weekly Clean-up, Messages and Removals (V2.2)

## 1. Weekly clean-up - what keeps the database small
| Data | Removed when | Setting (days, 0 = off) |
|---|---|---|
| Read notifications | older than 7 days | `RETENTION_NOTIFICATIONS_READ_DAYS` |
| Any notification | older than 30 days | `RETENTION_NOTIFICATIONS_ALL_DAYS` |
| Audit log rows | older than 90 days | `RETENTION_AUDIT_DAYS` |
| Login sessions | older than 15 days (revoked: 7 days) | `RETENTION_SESSIONS_DAYS` |
| Excel imports that were only previewed / rejected / failed (rows, change list, stored file) | older than 30 days | `RETENTION_EXCEL_DAYS` |
| Applied Excel imports | older than 90 days keep only their summary; the newest import of each order is kept whole | `RETENTION_EXCEL_APPLIED_DAYS` |
| Uploaded files no database row points at | older than 7 days | `RETENTION_ORPHAN_FILE_DAYS` |
| Backup ZIPs | all but the newest 14 | `RETENTION_BACKUPS_KEEP` |
Afterwards `VACUUM (ANALYZE)` reuses the freed space. **Never removed:** production logs, stock ledger, workflow history, XP awards, orders, components, users, stock items.
Switch everything off with `RETENTION_ENABLED=false`. Check the last run in the app (owner) or `GET /system/retention`.

## 2. Messages
Everybody can delete their own notifications (trash icon) or **Clear read**. Administrators and the owner can open **Sent** (Alerts tab) to **edit** a message for everyone (recipients see "edited")
or **unsend** it (removed from every inbox). Only the sender - or the owner - can do this.

## 3. Removing things
| Thing | Who | Result |
|---|---|---|
| Order | owner, admin | erased if nothing refers to it, else archived (restorable); running order with production must be cancelled first |
| Department | owner, admin | people and machines kept, detached; erased, or deactivated if stock history names it |
| Machine | owner, admin | erased, or retired (hidden) if production history names it |
| Stock item | owner, admin | remaining stock written off via the ledger, then erased or archived; same spec added again revives it |

## 4. XP
Owner: none. Administrator: +5 per task assigned, +3 per manual stock update, max 150 a day. Employee: production XP as before.
