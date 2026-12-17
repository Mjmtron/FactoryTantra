# Employee Management

Accounts, deactivation, archive, deletion, preferences, XP and corrections. (Merges the former employee-management, assignment, XP, skills and corrections guides.)

## Four account operations (V4.0)
| Operation | What happens | History |
|---|---|---|
| **Deactivate** | Login blocked immediately, all sessions revoked, unfinished assignments released per existing rules, no new assignments | kept |
| **Reactivate** | Same account restored (also from Archived) with its role permissions; lock and failed-login counters cleared | kept |
| **Archive** | A deactivated account moves to **Archived Employees** (`GET /users?status=archived`); *Unarchive* returns it to the Deactivated list | kept |
| **Delete permanently** | Only if the account has **no history at all**. `GET /users/{id}/deletion-check` explains exactly why it is blocked (production, inventory, workflow, tasks, bonus XP, audit, uploads, machine records). **Never** silently turns into a deactivation | n/a |

Rules: you cannot delete yourself; the **last active owner** cannot be deactivated, deleted or demoted; users can never manage an account at or above their own rank (only the owner manages admins/developers). All operations are audited (`user.deactivate|reactivate|archive|unarchive|delete`).
List filter: `GET /users?status=active|deactivated|archived|all` (default excludes archived).

## Roles
Owner, Admin, Employee and **Developer** (V4.0). See [Permissions Matrix](../07_Reference/Permissions_Matrix.md) and [Authentication and Permissions](../04_Technical/Authentication_and_Permissions.md). Developer accounts need passwords of 12+ characters with letters and digits; promoting an existing account to Developer requires setting a new strong password in the same request.

## Preferences and automatic assignment
Employees may have a primary and secondary process, other eligible processes, an auto-assign switch and a maximum active tasks value (`/users/{id}/preferences`). **Owner and Developer accounts have no task preferences:** the API answers HTTP 422 to any change, `GET` reports `applicable: false`, and they are excluded from assignment (`production.update_own` is not enough: the role must not be owner/developer).

## XP, levels, achievements
XP defaults to **order mode**: it belongs to a company order and a verified milestone (one stage of one order complete), never to the number of parts or pieces. Pool = base x complexity x size x quality x on-time (defaults: base 6, size weight 0.5 capped at 2.0, on-time 1.1, daily cap 120). The pool is split among the people who logged finished pieces on the stage, in proportion to their pieces. Each share is one append-only ledger row with an idempotency key. **Owners and developers never earn XP.** Modes `legacy` and `adaptive` remain selectable (`PUT /xp/mode`, `xp.configure`, owner only). Achievements and leaderboards: `/achievements`, `/leaderboards`. Performance records (`/performance/me`) are separate from XP and attribute corrections to the original employee.

## Corrections
Wrong production entries are corrected through an authorised correction (append-only ledgers; the original is never edited). Corrections are attributed to the original employee.
