# Factory Tantra V4.3 - Windows Server Guide (PowerShell)

Every command below can be pasted into **Windows PowerShell 5.1 or PowerShell 7**. They use the scripts that ship in `Factory_Server\scripts\`
and the real file names of this project. **Honest status:** the scripts were syntax-checked with the PowerShell parser (0 errors in all 17), but
**nobody has run them on a Windows machine yet** (the author has no Windows). Work through section 18 (Test list) on the server and report
anything that differs.

**Requirements this project actually has**
- Windows 10 or 11 (64-bit), PowerShell 5.1 or newer.
- Python **3.10 to 3.13** (the installer refuses 3.9 and older; install "for all users" and tick *Add python.exe to PATH*).
- PostgreSQL **14 or newer** (the EDB installer; remember the `postgres` superuser password).
- Tailscale (for access from phones outside the building).
- Node.js **20 or newer** - only if you want to *rebuild* the desktop app. The ready-made desktop build is already inside the server package.

Throughout this guide, open PowerShell **as Administrator** and move into the folder that contains `run_server.py` (the unzipped `Factory_Server` folder).
Wherever you put it, the scripts find their own location. Set this once per window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
cd "<the folder that contains run_server.py>"      # example: cd D:\FactoryTantra\Factory_Server
Get-ChildItem run_server.py                          # must list the file; if not, you are in the wrong folder
```

---
## 1. First-time server installation

1. Install the prerequisites (skip any you already have). If `winget` is available:
```powershell
winget install --id Python.Python.3.12 --scope machine -e
winget install --id PostgreSQL.PostgreSQL.16 -e
winget install --id Tailscale.Tailscale -e
```
   If `winget` is missing, download the same three installers by hand (python.org, postgresql.org/download/windows, tailscale.com). Close and reopen PowerShell afterwards.
2. Check them:
```powershell
python --version
Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe"
```
3. Run the installer (creates the Python environment, the database, `.env` with random secrets, applies migrations, creates the owner account):
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner" -Service
```
   It asks once for the PostgreSQL `postgres` password and for the owner's password. `-Service` also runs section 8 (start at Windows start-up).
   Leave `-Service` off if you want to start the server by hand first.

## 2. Python environment (what the installer does, if you want to do it by hand)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe --version
```

## 3. PostgreSQL installation and configuration (by hand)
The installer does this for you. Manually (replace `YOUR_DB_PASSWORD` with a long random password and use the same one in `.env`):
```powershell
$psql = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" | Sort-Object FullName -Descending | Select-Object -First 1).FullName
& $psql -U postgres -h localhost -c "CREATE ROLE tantra LOGIN PASSWORD 'YOUR_DB_PASSWORD';"
& $psql -U postgres -h localhost -c "CREATE DATABASE factory_tantra OWNER tantra;"
Copy-Item .env.example .env      # then edit .env: DATABASE_URL=postgresql+psycopg://tantra:YOUR_DB_PASSWORD@localhost:5432/factory_tantra
```
Security: leave PostgreSQL listening only on this PC (the default `listen_addresses = 'localhost'`). Never open port 5432 in the firewall.
`.env` must contain a real `SECRET_KEY` of 32+ characters - **V4.3 refuses to start with the placeholder** (`CHANGE_ME_IN_PRODUCTION`). Create one:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 4. Database initialisation and migrations
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head      # creates / upgrades all tables; never deletes your records
.\.venv\Scripts\python.exe -m alembic current            # should print 0026 (head)
.\.venv\Scripts\python.exe -m scripts.create_owner --username owner --full-name "Factory Owner"     # only if no owner exists yet
```
V4.3 adds three migrations: `0024` (production-participation flag), `0025` (order claims), `0026` (append-only audit log). A normal server start applies them automatically.

## 5. Backend startup
```powershell
.\scripts\start_server.ps1                       # uses the start-up task if installed, otherwise starts the runner for this session
.\scripts\server_status.ps1                      # one-screen summary; exit code 0 = healthy
# or run it in the foreground to watch it (Ctrl+C stops it):
.\.venv\Scripts\python.exe run_server.py --port 8000
```

## 6. Desktop application installation
The desktop application is a web app **served by the backend** at `http://localhost:8000/desktop/`. Nothing to install on the server: the built version is in `app\web\desktop\`.
To rebuild it from the `Desktop_Source` folder after changing the source (needs Node 20+):
```powershell
cd "<the Desktop_Source folder>"
npm install --legacy-peer-deps
npm run build
Copy-Item -Path .\dist\* -Destination "<Factory_Server>\app\web\desktop\" -Recurse -Force
```
(`--legacy-peer-deps` is needed because one UI library declares an older React range; it works with the versions in `package-lock.json`.)

## 7. Desktop application startup
```powershell
.\scripts\desktop_launcher.ps1                  # waits for the backend, then opens the desktop in its own window; never opens a second one
.\scripts\desktop_launcher.ps1 -Restart         # close that window and open a fresh one
Start-Process "http://localhost:8000/desktop/"  # or simply open it in any browser
```
If your port is not 8000, the launcher reads `PORT` from `.env`. Its log: `storage\logs\desktop_launcher.log`.

## 8. Windows automatic start (backend + desktop)
Run once, as Administrator:
```powershell
# Backend at Windows start-up (works with nobody signed in): dedicated low-privilege account, restart on failure, nightly backup 02:00,
# firewall rule for Tailscale only, PostgreSQL + Tailscale set to start automatically. Add -ConfigurePower to stop sleep/hibernate.
powershell -ExecutionPolicy Bypass -File .\scripts\install_service.ps1 -ConfigurePower
# Desktop window when this Windows user signs in (opens only after the backend answers):
powershell -ExecutionPolicy Bypass -File .\scripts\install_desktop_launcher.ps1
```
**Firewall (changed in V4.3):** by default the server port is reachable **only over Tailscale (100.64.0.0/10)**. Phones and PCs on the factory Wi-Fi/LAN
cannot connect. If this PC's own LAN must reach it, add `-AllowLocalNetwork` to `install_service.ps1`.

**Honest limit - the desktop window:** the *backend* starts at power-on with nobody signed in. A *window* needs a signed-in Windows session, so the desktop
opens when that user signs in. For "power on and the desktop appears" configure Windows automatic sign-in for that user with Microsoft Sysinternals **Autologon**
(it stores the password encrypted). Security trade-off: anyone who can switch the PC on gets that session, so use a normal (non-admin) user, lock the screen
(`Win+L` or an inactivity lock) and keep the PC in a locked room. This guide's scripts never store a password.

To remove: `.\scripts\uninstall_service.ps1` and `.\scripts\install_desktop_launcher.ps1 -Remove`.

## 9. Updating the application
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\update.ps1 -NewPackage "D:\Downloads\Factory_Tantra_V4.3_Server.zip"
```
It makes a verified backup, stops the server, copies the new program files (keeps `.env`, `.venv`, `storage\`), installs packages, runs migrations, starts
the server and checks it. Afterwards press **Ctrl+F5** in the desktop window and install the matching Android app.
Before the first update also copy the whole program folder somewhere safe so you can go back: `Copy-Item . "D:\Backup\Factory_Server_before_update" -Recurse`.

## 10. Restarting services
```powershell
.\scripts\restart_server.ps1                        # clean stop, then start
.\scripts\stop_server.ps1                           # clean stop only (starts again at the next Windows start-up)
Restart-Service -Name (Get-Service "postgresql*").Name      # restart PostgreSQL (stop the app first: .\scripts\stop_server.ps1)
.\scripts\desktop_launcher.ps1 -Restart             # only the desktop window
```

## 11. Checking server health
```powershell
.\scripts\server_status.ps1                         # task, runner, backend, PostgreSQL, Tailscale, disk, recent log
.\scripts\health_check.ps1 -CheckDesktop            # exit code 0 = healthy, 1 = problem
Invoke-RestMethod http://localhost:8000/status      # {"backend":"ok","database":"ok","version":"4.3.0"}
Get-ScheduledTask FactoryTantraServer, FactoryTantraBackup, FactoryTantraDesktop | Get-ScheduledTaskInfo
```

## 12. Viewing logs
```powershell
Get-Content .\storage\logs\service.log -Tail 80             # the runner: starts, restarts, hangs
Get-Content .\storage\logs\server.log -Tail 80              # the backend's own output
Get-Content .\storage\tantra.log -Tail 80                   # application log
Get-Content .\storage\logs\desktop_launcher.log -Tail 40    # desktop launcher
Get-Content .\storage\logs\server.log -Wait -Tail 20        # live view (Ctrl+C to stop)
Select-String -Path .\storage\logs\*.log -Pattern "ERROR|Traceback" | Select-Object -Last 20
```
Passwords and tokens are never written to these logs. Rotation is automatic (2-5 MB files, 5 copies).

## 13. Database backup
```powershell
.\scripts\backup.ps1                       # verified backup now -> storage\backups\tantra_YYYYMMDD_HHMMSS.zip (database + uploaded files)
.\scripts\backup.ps1 --keep 30             # keep the newest 30 (default 14)
Get-ChildItem .\storage\backups | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name, Length, LastWriteTime
```
A backup also runs every night at 02:00 once `install_service.ps1` has been run. **Copy backups off this PC** (USB disk or another computer) regularly:
```powershell
Copy-Item (Get-ChildItem .\storage\backups\tantra_*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName "E:\FactoryTantraBackups\"
```
Backups contain all factory data and the uploaded files: keep the copy somewhere only the owner can open.

## 14. Database restoration
```powershell
.\scripts\stop_server.ps1
.\scripts\restore.ps1 .\storage\backups\tantra_YYYYMMDD_HHMMSS.zip       # asks you to type RESTORE; a safety backup of the CURRENT data is made first
.\scripts\start_server.ps1
.\scripts\server_status.ps1
```

## 15. Troubleshooting common errors
| What you see | Cause | Fix (paste) |
|---|---|---|
| `SECRET_KEY in .env is missing, a placeholder or shorter than 32 characters` | V4.3 safety check | `python -c "import secrets; print(secrets.token_urlsafe(48))"` and put the result after `SECRET_KEY=` in `.env`, then `.\scripts\restart_server.ps1`. **All phones are signed out once.** |
| `Cannot reach PostgreSQL with the DATABASE_URL in .env` | PostgreSQL stopped, or wrong password | `Get-Service postgresql*` ; `Start-Service (Get-Service postgresql*).Name` ; check `DATABASE_URL` in `.env` |
| `The database tables are missing or out of date` | migrations not applied | `.\.venv\Scripts\python.exe -m alembic upgrade head` |
| Port already in use | another program on 8000 | `Get-NetTCPConnection -LocalPort 8000 | Select-Object OwningProcess` then `Get-Process -Id <number>`; or change `PORT=` in `.env` |
| Phone cannot connect | Tailscale off, or firewall | on the PC: `tailscale status`; on the phone: Tailscale ON. Check `Get-NetFirewallRule -DisplayName "Factory Tantra (TCP)" | Get-NetFirewallAddressFilter` |
| Phone cannot connect **from the factory Wi-Fi** | by design (V4.3 default) | use mobile data + Tailscale, or reinstall the rule with `-AllowLocalNetwork` |
| `running scripts is disabled on this system` | PowerShell policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force` |
| Service cannot read Python (`...under a user profile`) | Python installed for one user | reinstall Python "for all users" (`C:\Program Files\Python312`), delete `.venv`, rerun `install.ps1` |
| Desktop shows a red "server is not reachable" bar | backend stopped / restarting | wait: it reconnects by itself; or `.\scripts\server_status.ps1` |
| Forgot the owner password | account recovery is done on the server | `.\.venv\Scripts\python.exe -m scripts.reset_password --username owner` (list accounts: `.\.venv\Scripts\python.exe -m scripts.list_users`) |
| `/docs` returns 404 | API docs are off by default (security) | developers only: add `ENABLE_API_DOCS=true` to `.env` and restart |
| `audit_logs is append-only` error | something tried to edit the audit trail | by design; only the retention job may delete (and only if `RETENTION_AUDIT_DAYS` > 0) |

## 16. What happens when the PC restarts, sleeps, loses network or loses power
(These behaviours come from `scripts\service_runner.py` and `install_service.ps1`; they are **not yet confirmed on a real Windows server** - see section 18.)
- **Normal restart / power-on:** PostgreSQL and Tailscale start automatically. 30 s after Windows starts, task `FactoryTantraServer` starts the runner, which waits for PostgreSQL, starts the backend and records READY in `storage\service_state.json`. Nobody needs to sign in. The desktop window opens when the chosen user signs in.
- **Sleep / hibernate:** the server stops answering while asleep. `-ConfigurePower` disables sleep, hibernate and disk spin-down on mains power. Without it, phones show "offline" until the PC wakes.
- **Backend crash or hang:** the runner restarts it (1 s to 60 s back-off); 6 failed health probes in a row count as a hang and trigger a restart.
- **Unexpected power loss:** PostgreSQL replays its write-ahead log on the next start, so committed records are kept. The last few seconds of unsaved work may be lost. Phones keep updates entered while the server was down and send them when it returns (each update carries a unique id so nothing is counted twice). A UPS is strongly recommended.
- **Network / Tailscale loss:** the server keeps running locally. Phones work offline and sync later. The desktop shows the red reconnect bar and reloads itself when the connection is back.
- **Shutdown:** `Stop-Computer` stops services cleanly. Use `.\scripts\stop_server.ps1` before maintenance.

## 17. Security checklist for this PC
- BIOS/Windows password, BitLocker on the drive that holds `storage\`, locked room.
- Windows Firewall ON; only the rule `Factory Tantra (TCP)` (Tailscale range) opens the port. Never forward the port on the router. Never publish PostgreSQL.
- Owner/Admin accounts: long passwords; the developer account needs 12+ characters.
- Keep `.env` private (it holds the database password and the token signing key). Back it up separately and securely.
- Install Windows and Python package updates monthly: `.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt` then `.\scripts\restart_server.ps1`.

## 18. Test list to run once on the real server (report anything that differs)
1. `install.ps1` finishes; `server_status.ps1` shows healthy. 2. Restart Windows with nobody signed in: within about 2 minutes `Invoke-RestMethod http://localhost:8000/status` answers.
3. Sign in: the desktop window opens once; run `desktop_launcher.ps1` again - still only one window. 4. `Stop-Process` the python backend: it comes back within a minute (see `service.log`).
5. Stop PostgreSQL for 30 s, start it: the app recovers by itself. 6. Pull the network cable / disable Tailscale: phones work offline; re-enable: they sync.
7. `backup.ps1`, then `restore.ps1` on a **test copy** of the data. 8. From the factory Wi-Fi, the phone must NOT connect; over mobile data + Tailscale it must.
9. `update.ps1` with this package over a copy of the old installation.
