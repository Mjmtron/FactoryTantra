# PostgreSQL Setup and Migrations

## Setup (Linux)
```bash
sudo apt install postgresql
sudo -u postgres psql -c "CREATE USER tantra WITH PASSWORD 'choose-a-strong-password';"
sudo -u postgres psql -c "CREATE DATABASE factory_tantra OWNER tantra;"
```
Put the connection string in `.env` (`DATABASE_URL=postgresql+psycopg://tantra:...@localhost:5432/factory_tantra`).
`scripts/install.sh` does these steps for you.

## Migrations (Alembic)
| Revision | Content |
|---|---|
| 0001 | Initial schema (orders, production, inventory, users, ledgers + triggers) |
| 0002 | `written_off_qty` |
| 0003 | Job titles, XP awards, settings |
| 0004 | **V2.1** three roles (supervisor -> employee), employee availability / preferences, task claiming columns, process time standards |
| 0005 | **V2.1** material families + thickness ranges, thickness list, sheet sizes, ledger traceability columns |
| 0006 | **V2.1** component identity (part number, drawing revision, sheet size, lifecycle), Excel sessions, component revisions |
| 0007 | **V2.1** process templates |

```bash
alembic current            # which revision the database is at
alembic upgrade head       # apply new migrations (never resets data)
alembic downgrade -1       # step back one revision (see warnings below)
```
**Migrations are not automatic**: after updating the server code run `alembic upgrade head`, then restart.
`/system/health` (owner) shows whether the database is at the latest revision.

## Safety rules
- All V2.1 migrations are additive except `0004`, which converts data in place: supervisors become employees (same user id,
  department, job title, tasks, history, XP; one audit row each), the `worker` role is renamed `employee`, the `supervisor`
  role row and its grants are removed. **Take a backup before upgrading** (`17_Backup_and_Restore`).
- Downgrading `0004` does not turn converted supervisors back; they stay employees.
- New NOT NULL columns on existing tables must have a `server_default` (rule for developers).
- Verified: upgrade base -> head, downgrade -> upgrade, and data-preserving upgrade tests for `0004`, `0005`, `0006`.


## V2.3 migrations
`0009_v23_awi_core` (xp_transactions with permanent-row trigger and opening balances, production_corrections, anomaly_records) and `0010_v23_skills` (skill requirements, profiles, assessments, training, task contributions, assignment overrides). Both are additive and reversible (`alembic downgrade 0008` drops their tables and history: back up first). The PostgreSQL user needs the right to create tables, indexes and triggers (the installer's `tantra` user has it). Step-by-step: guide 41.
