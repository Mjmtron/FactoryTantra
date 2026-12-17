# Factory Tantra V4.1: Implementation Report

Version 4.1.0. Built on the V4.0 code you uploaded (`server_v4.zip`): inspected first, nothing rebuilt, no data removed. Migrations 0018, 0019, 0020 only **add** things.

## 1. Your priority, and how it was designed in
*"Work must be completed, and the person who worked must get their XP."* So: no task is locked to one person; any eligible employee of the department can continue and finish it; joining is permanent; every update is an append-only record with who/when/how many; XP is paid to **everyone who logged work** on a stage, once, whoever finishes it.

## 2. Status by phase (honest)
| # | Phase | Status | Notes |
|---|---|---|---|
| 1 | Inspect existing project | Done | findings below |
| 2 | Department work, joining/sharing, history, XP | Done (server, desktop); Android written, **not compiled** | admin "assign to department" works through stage-to-department mapping; no per-task override |
| 3 | Permissions | Done | every route audited by test; Owner configures Admin in a new screen. **Not decided by you:** what else Admin should lose (nothing was removed) |
| 4 | Audit log search | Done | partial, case-insensitive, filters, paging |
| 5 | Profitability | Done | editable by the Owner; nothing assumed zero; variance only where both figures exist |
| 6 | Drawing Vault | Chain works and tested; **your PC's problem not reproduced** | `.env` now loaded by absolute path; screen shows what the server loaded and what a folder contains |
| 7 | QR label PDF | Fixed | desktop sent an invalid `duplicate_policy`; QR decoding verified by an existing test; label text verified by browser test |
| 8 | Department management | Done | |
| 9 | Notifications | Done | unread, bulk, filters; deleting never touches business records |
| 10 | Inventory | Done | no stock value (no unit prices stored) |
| 11 | Sheet management | Done | used/reserved/remaining, issue/return, count, history, 4x8 and 5x10 ft + custom |
| 12 | Quality Control | Fixed + made actionable | 404 was the dev-server proxy; screens now review/dismiss/approve/reject. **Last browser test of this screen did not finish** |
| 13 | Desktop completion | Done | Machines, Quality, etc.; see the Parity Matrix |
| 14 | Testing | See Test Report | |
| 15 | Delivery | This package | |

## 3. Bugs found in the existing system and fixed
1. QR labels: desktop sent `duplicate_policy: "skip"` (server accepts ask/separate/merge). Now sends `ask` and lets you choose on duplicate drawing numbers.
2. Quality Rework/Corrections 404: the Vite dev proxy did not list `/rework` and `/corrections`.
3. Audit search matched the action name exactly.
4. Desktop never offered "Update progress" after the first partial update (`partially_completed`).
5. Drawing Vault: `.env` read relative to the working directory; "Check" never said what it found; removed folders could not be re-registered; file names like `BR-105 R2.pdf` matched nothing; shared-work colleagues were refused the PDF.
6. XP: daily cap silently dropped earned XP; cancelled orders paid nothing; workers with only rejected pieces got nothing.
7. Department delete silently detached people and machines even with open work.
8. Two of my own mistakes caught by tests before delivery: a hook crash on the Drawing Vault screen, and a variance total that treated missing estimates as zero.

## 4. Decisions made on your behalf (you asked me not to wait)
Change any of them; each is small and isolated.
| Decision | Where |
|---|---|
| XP stays split by good pieces logged; anyone who worked gets at least a minimal share; someone who only joined gets none | `order_xp._weight` |
| Daily-cap excess is carried over (setting `cap_mode`: `carry_over` default, or `trim` = old behaviour) | `order_xp`, XP settings |
| Cancelled order pays stage pool x completed/ordered pieces, split as usual, once | `order_xp.settle_cancelled` |
| "Claim" on a task someone leads = join; the first update by an eligible employee auto-joins | `assignment.claim_task`, `production._authorise_update` |
| Admin keeps every permission it had; Owner-only stays Owner-only | `core/permissions.py` |
| Worker access to a drawing: old rule kept + participants + department colleagues | `drawings.can_view_component_drawing` |
| Transportation added as a cost type; variance = actual - estimate for matched types only | `models/finance.py`, `owner_analytics` |
| Version labelled 4.1.0 everywhere | server, desktop, Android |

## 5. What is NOT verified (please test first)
1. Windows: installer, service, firewall, paths, OneDrive, power settings. Nothing was run on Windows.
2. Android: new screens never compiled or run (no Flutter SDK). Run `flutter analyze` and `flutter test`.
3. A final complete backend run after the last 9 tests were added (see Test Report).
4. Your Drawing Vault folder: open it, press **Check**, read what it says.

## 6. Where everything is
Server `Factory_Tantra_V4.1_Server.zip` (desktop app already built inside `app/web/desktop`), source `Factory_Tantra_V4.1_Desktop_Source.zip`, `Factory_Tantra_V4.1_Android.zip`, `Factory_Tantra_V4.1_Documentation.zip` (Installation Guide for Windows 10/11, feature guides, developer notes, API/permission/database references generated from the code), this report, and `CONTINUE_HERE.md` for a new chat.


---
## Update after V4.1 (drawings, task departments, stock value)

Version string unchanged (4.1.0). Migration head **0023** (0021 drawings, 0022 task departments, 0023 stock unit price): all additive, downgrade tested.

| Item | Result |
|---|---|
| Excel "PDF Name" column, import, export, template, bulk editor | done, tested |
| Order drawing folder, auto-link of exact names, manifest, probable/choose/missing/unlisted | done, tested, browser-checked |
| Per-task department access | done, tested, browser-checked |
| Stock valuation (owner/finance only) | done, tested, browser-checked |
| Android: pending order XP card, notification multi-select | written; syntax-parsed only (not compiled) |
| Windows installation | scripts reviewed, database upgrade rehearsed; installer not run on Windows |
| In-app Help Centre topics for the new features | **not written** (these guides are the documentation) |

## Behaviour change
Before: an exact unique drawing match always waited for an administrator's click. Now it is linked automatically, **only inside the order's own folder**. Orders without a folder behave as before.

## Files
Server: `services/order_drawings.py`, `services/task_departments.py`, `api/drawings.py` (manifest endpoints), `api/inventory.py` (valuation), `api/production.py` (task departments), `services/excel_sync.py`, `services/importer.py`, `services/assignment.py`, `services/task_sharing.py`, `services/production.py`, migrations 0021-0023. Desktop: `pages/OrderDrawings.tsx`, `pages/TaskAccess.tsx`, `pages/StockValue.tsx`, `components/FolderPicker.tsx`, `pages/Orders.tsx`, `pages/Lists.tsx`. Android: `features/awi/pending_order_xp_card.dart`, `features/alerts/notifications_screen.dart`, `features/awi/xp_history_screen.dart`.
