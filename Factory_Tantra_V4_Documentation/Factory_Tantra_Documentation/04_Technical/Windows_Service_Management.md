# Windows Service Management

How Factory Tantra starts by itself on the Windows 11 server computer, how it recovers, and how to operate it.

> **Honest status.** The supervisor (`scripts/service_runner.py`) is tested with real processes on Linux (9 automated tests: single instance, waiting for PostgreSQL, READY detection, crash/hang/Developer-restart recovery, clean shutdown, state and logs). The **PowerShell scripts, the dedicated service account, Task Scheduler registration, firewall and power settings were written and reviewed but NOT executed**: the build environment has no Windows or PowerShell. Work through the test list at the end on the real server before relying on them, and report anything that differs.

## Design
Windows start-up -> PostgreSQL service (automatic) and Tailscale service (automatic) -> **Task Scheduler task `FactoryTantraServer`** (trigger *At startup*, 30 s delay, runs whether or not anyone is signed in) -> `service_runner.py` -> waits for PostgreSQL -> starts the backend (uvicorn) -> waits for `/status` -> READY (the desktop app is served by the same process; the drawing scanner and other background tasks start inside the backend) -> the runner keeps probing.
Task Scheduler was chosen over a native Windows Service because it needs no extra service-wrapper software, can run as a dedicated account without interactive logon, and restarts a failed task by itself; the Python runner adds what Task Scheduler cannot: waiting for the database, restarting only the backend, hang detection and a clean shutdown.

| Requirement | How it is met |
|---|---|
| Start at boot, no one logged in | task trigger *At startup*, principal with stored credentials (`LogonType Password`) |
| Dedicated least-privilege account | local user `FactoryTantraSvc`: not an administrator, hidden from the sign-in screen, interactive and Remote Desktop logon denied, only "log on as a batch job"; read access to the app, **modify only `storage\`**, read access to the drawing library roots. `-UseSystemAccount` falls back to SYSTEM |
| Restart after failure | runner restarts the backend (backoff 1-60 s); task settings restart the runner (every minute, up to 999 times); PostgreSQL and Tailscale services are set to restart themselves |
| Retry database connections | runner waits and retries until PostgreSQL answers (never gives up by itself); the backend also reconnects |
| Predictable logs | `storage\logs\service.log` (runner), `server.log` (backend output), `tantra.log` (application, rotating), `install_service.log` |
| Clean shutdown | `stop_server.ps1` writes `storage\stop.flag`; the runner stops the backend gracefully (Ctrl-Break/SIGTERM, 30 s) and exits 0; force only as a last resort |
| No duplicate processes | exclusive lock `storage\tantra.lock` (a second runner exits with code 2); a server already answering on the port is never doubled; task setting *do not start a new instance* |
| Health checks | `/status` (public, minimal), `health_check.ps1`, `server_status.ps1`, `--status` of the runner, Developer Console |

## Install
1. Install the application first with `scripts\install.ps1` (Python **for all users**, PostgreSQL, `.env`, owner account). See [Installation Guide (Windows)](../01_Getting_Started/Installation_Guide_Windows.md).
2. As Administrator, in `Factory_Server`:
   ```
   powershell -ExecutionPolicy Bypass -File .\scripts\install_service.ps1 -ConfigurePower
   ```
   It checks Python/PostgreSQL/Tailscale, sets service start types, creates the account and permissions, registers the two tasks, opens the firewall for the Tailscale range and local subnet, optionally sets power options, starts the server and waits for READY. Output goes to `storage\logs\install_service.log`. Re-running is safe.
3. Open `http://localhost:8000/desktop/`.

## Commands (all in `scripts\`, PowerShell 5.1)
| Script | Purpose |
|---|---|
| `install_service.ps1` | install/update start-up task, account, permissions, firewall, power |
| `uninstall_service.ps1` | stop cleanly and remove tasks and firewall rule (`-RemoveAccount` deletes the account); data untouched |
| `start_server.ps1` | start (task if installed, otherwise this session only); waits for READY |
| `stop_server.ps1` | clean stop via `stop.flag`; keeps the start-up task |
| `restart_server.ps1` | stop then start |
| `server_status.ps1` | task, runner pid, runner state, backend answer, PostgreSQL, Tailscale, disk, last log lines; exit 0/1 |
| `health_check.ps1` | one-shot probe for you or a monitor (`-Quiet`, `-CheckDesktop`); exit 0/1 |
| `start.ps1` `stop.ps1` `restart.ps1` `health.ps1` | old names, now thin wrappers (one mechanism only) |
| `backup.ps1` `restore.ps1` | see [Backup and Restore](../05_Maintenance/Backup_and_Restore.md) |
Do not also start the server by hand (`start_server.bat`) while the task is installed: the port is taken and the second copy is refused.

## Developer Console restart
The runner sets `ALLOW_SERVICE_RESTART=true` for the backend it starts, so *Maintenance > Restart backend service* works exactly when a supervisor exists: the backend exits with code 3, the runner records it and starts a new backend. (Tested end to end, including the audit row.) Started any other way, the button refuses with an explanation.

## Power failure and sleep
- **BIOS/UEFI:** set *Restore on AC Power Loss* (names vary: "AC Back", "After Power Loss") to **Power On**. Windows cannot do this itself. Without it the PC stays off after a power cut and nobody can reach the system.
- Windows: `-ConfigurePower` disables sleep, hibernate and disk spin-down on mains power and turns Fast Startup off. If the computer is a laptop keep it plugged in. Also set Windows Update *active hours* / restart policy so updates do not reboot it during production.
- A UPS (battery) protects the database from sudden power loss.
- **Remote access is impossible while the computer is off or disconnected.** Phones keep recording work offline and sync later.

## Operating notes
Updating the application: stop, replace the application folder, start (the task path is unchanged if the folder is the same); see [Update and Upgrade](../05_Maintenance/Update_and_Upgrade.md). Changing `.env` needs a restart. Moving the application folder needs `install_service.ps1` again.
Python must be installed for all users (the service account cannot read a per-user Python). The installer checks the virtual environment and says so.

## Manual test list (run once on the real server; none of this was executed by the author)
1. `install_service.ps1 -ConfigurePower` finishes with READY; `server_status.ps1` all green.
2. **Reboot** with nobody signing in: after ~2 minutes `http://localhost:8000/status` answers; `service.log` shows *PostgreSQL reachable*, *backend started*, *READY*.
3. From another computer on Tailscale, `http://<server>:8000/desktop/` opens and signs in.
4. End the python backend process in Task Manager: within seconds `service.log` shows *restart #1* and `/status` answers again.
5. Stop the PostgreSQL service: `/status` says database `unavailable`; start it: it recovers without restarting the backend.
6. `stop_server.ps1` reports *stopped cleanly*; `start_server.ps1` brings it back.
7. Sign in as a developer: *Restart backend service* works.
8. Pull the power cable (BIOS option set): the server returns by itself.
9. A phone on mobile data **without** Tailscale cannot open the address (firewall + private network).
