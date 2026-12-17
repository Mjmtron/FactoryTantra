# Installation Guide: Windows 10 and Windows 11 (server computer)

For the factory computer that runs the server. Allow about 45 minutes. You do **not** need Node.js, React, Flutter or Android Studio on this computer: the desktop app is already built inside the server package.

> **Honest status.** The server, the database, the desktop app and all business rules were tested automatically on Linux (520 automated backend tests in the last complete run, plus browser tests of the desktop screens). The Windows-specific steps below (installer script, service account, Task Scheduler, firewall, power settings, Windows paths) were written and reviewed but **were not run on Windows by the author**. Follow the *Check* section at the end, and tell the developer about any difference. Nothing in this guide deletes data.

Two situations are covered: **A. brand-new installation** and **B. upgrade from V4.0 (or V3.x)**. Skip to B if the factory already runs Factory Tantra.

---

## 0. What you need
| Item | Why |
|---|---|
| Windows 10 (64-bit, version 21H2 or newer) **or** Windows 11 | the server computer |
| An administrator account | to install and register the service |
| 4 GB RAM, 20 GB free disk (more if you keep many drawings) | |
| A fixed place and a power plug (a UPS is strongly recommended) | the server must stay on |
| Internet (installation only) | to download Python, PostgreSQL, Tailscale |
| The release package `Factory_Tantra_V4.1_Server.zip` | the server and the desktop app |

---

## A. Brand-new installation

### A1. Put the drawing library on THIS computer
The server can only read folders that exist **on the computer it runs on** (not on another PC, not a phone). Create a folder such as:

```
D:\Factory Tantra\Ref PDF\<Company>\<Product>\BR-101 Rev A.pdf
```

* A space in a folder name (for example `Ref PDF`) is fine.
* Avoid a folder under your personal **Desktop** or **Documents** if OneDrive is switched on: Windows may keep the files only in the cloud (the folder is then not really on this disk). If you must, right-click the folder and choose *Always keep on this device*.
* Name each PDF with its drawing number first: `BR-101.pdf`, `BR-101 Rev A.pdf`, `BR-105 R2.pdf`, `BR-105_v3.pdf`. The system matches the drawing number written in the order with the file name.

### A2. Install the prerequisites
| Software | How |
|---|---|
| **Python 3.12** (python.org) | tick **Add python.exe to PATH** and choose **Install for all users** (so the service account can run it) |
| **PostgreSQL 16** (EnterpriseDB installer) | remember the `postgres` password; keep port 5432; let it install as a Windows service |
| **Tailscale** (tailscale.com/download) | sign in with the factory account; enable *Run unattended* (only needed for remote access, see section A6) |
| **Chrome or Edge** | to use the desktop app |

Windows 10 note: Python 3.12 and PostgreSQL 16 run on Windows 10 64-bit. 32-bit Windows is not supported.

### A3. Install Factory Tantra
1. Extract `Factory_Tantra_V4.1_Server.zip` to a **permanent** folder with a short path, for example `C:\FactoryTantra\Factory_Server` (not Desktop, not Downloads).
2. Open **PowerShell as Administrator**, go to that folder, and run:
   ```
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner" -Service
   ```
   It creates a virtual environment, installs the Python packages, writes `.env` with random secrets, creates the `factory_tantra` database and the `tantra` database user (it asks the `postgres` password once), applies all migrations, asks you to choose the **owner's password**, and (because of `-Service`) registers the start-up task, a dedicated service account, the backup task, the firewall rule and the power settings.
3. When it prints **READY**, open **http://localhost:8000/desktop/** and sign in as the owner.

### A4. Connect the drawing library
1. Open the file `C:\FactoryTantra\Factory_Server\.env` in Notepad. **This exact file** is the one the server reads (since V4.1 it is found by its full path, no matter how the server is started).
2. Add a line with the approved root (several roots are separated by `;`). Do not put quotes around it:
   ```
   DRAWING_ALLOWED_ROOTS=D:\Factory Tantra\Ref PDF
   ```
3. Save, then re-run `.\scripts\install_service.ps1` once (it gives the service account read access to that folder) and `.\scripts\restart_server.ps1`. **Settings are read when the server starts, so a restart is always needed after editing `.env`.**
4. In the app: **Drawing Vault > Browse Drawing Library > Ref PDF > Register this folder & scan**.
5. Press **Check** next to the folder. It says how many PDFs it found. If it says *0*, it also says what it found instead (for example "12 files, all .dwg") or that the folder is empty.
6. If the yellow message "Folder browsing is not enabled" appears, it names the exact `.env` file this server read and whether it was found. Edit **that** file.
7. Open an order: **Link all certain matches** links every part whose drawing number matches exactly one PDF. Parts with no match or several matches are left for a person to choose.

### A5. Create the people
*Departments*: create each department, choose the production stages it handles, add its employees. *Employees*: create accounts (role Employee / Admin). See the [Owner Guide](../02_User_Guides/Owner_Guide.md).

### A6. Remote access and phones
* **Same network (Wi-Fi in the workshop):** on each Android phone open the app, enter the server address, for example `192.168.1.50:8000` (find it with `ipconfig` on the server computer, *IPv4 Address*). Give the server computer a fixed address in your router.
* **From outside:** use Tailscale (see [Tailscale Networking](../04_Technical/Tailscale_Networking.md)) and enter the Tailscale address of the server computer on the phone.
* Windows Firewall: the installer opens port 8000 for the private network. If a phone cannot connect, see Troubleshooting.

### A7. Power and BIOS
Set the BIOS option **Restore on AC Power Loss = Power On**, so the computer (and the server) comes back after a power cut. See [Windows Service Management](../04_Technical/Windows_Service_Management.md).

### A8. Check (please do all of these)
1. `.\scripts\server_status.ps1`: everything green.
2. Open `http://localhost:8000/status`: it shows `backend ok`, `database ok` and version **4.1.0**.
3. In the app: **Settings / Developer > Versions** shows the schema as up to date (**0020**).
4. Create a test order, register the drawing folder, link drawings, open a part's PDF.
5. Restart the computer, do not log in, wait two minutes, open `http://<server>:8000/desktop/` from another computer: the server must be back by itself.

---

## B. Upgrade from V4.0 to V4.1
**Takes about 15 minutes. Do it outside working hours.**

1. **Back up first.** In PowerShell in the *old* server folder: `python -m scripts.backup` (or `.\scripts\backup.ps1`). Copy the resulting zip to another drive. Also (optional but recommended) run the PostgreSQL dump:
   ```
   "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -h localhost -U tantra -Fc factory_tantra -f D:\Backups\factory_tantra_before_V4_1.dump
   ```
2. Stop the service: `.\scripts\stop_server.ps1`.
3. Extract `Factory_Tantra_V4.1_Server.zip` into a **new** folder next to the old one (e.g. `C:\FactoryTantra\Factory_Server_4_1`). Copy from the old folder into the new one: `.env` and the whole `storage\` folder. Do **not** copy `app\`.
4. Start the new server once by hand to apply the database changes: open PowerShell in the new folder and run `python run_server.py` (it installs missing Python packages, takes a backup, and applies migrations **0018, 0019, 0020**). These migrations only **add** two tables and one column; nothing is removed or rewritten: `task_participants` (existing assignees and everyone who already logged work are copied in), `xp_deferred`, and `departments.description`.
5. Press Ctrl+C once it says it is running, then re-run `.\scripts\install_service.ps1` from the new folder so the service points at it. Start: `.\scripts\start_server.ps1`.
6. Check section A8 (version 4.1.0, schema 0020).
7. Install the new Android APK on the phones (over the old one). Old app versions keep working with the V4.1 server.

**Rolling back:** stop the server, start the old folder, and either restore the pre-upgrade backup (`python -m scripts.restore`) or run `alembic downgrade 0017` from the new folder (removes only the V4.1 additions). Keep the backup until you are satisfied.

**What changes for the people:** work is now shared by department; the first person to log work on a task is automatically on it, and anyone in the department can continue it. See [Shared Work and XP](../03_Feature_Guides/Shared_Work_and_XP.md).

---

## Manual alternative (testing only)
Double-click `start_server.bat`: it runs in a window and stops when the window closes. Not for production.

## Uninstall
`.\scripts\uninstall_service.ps1` (data stays). To remove everything, delete the folder and drop the database.

## Common problems
| Symptom | What to do |
|---|---|
| Phone cannot connect | `ipconfig` on the server, check the address; both on the same Wi-Fi; Windows network profile must be *Private*; run `install_service.ps1` again to re-create the firewall rule |
| "Folder browsing is not enabled" | the message shows which `.env` was read; edit that file; restart the server |
| Folder says *empty* / 0 PDFs | press **Check**: it lists what is inside; the folder must be on the server computer; OneDrive "online-only" files do not count |
| `python` not found by the service | reinstall Python with *Install for all users* |
| Server not back after power cut | BIOS *Restore on AC Power Loss*; Task Scheduler task *FactoryTantra* must be enabled |
| Anything else | [Troubleshooting](../05_Maintenance/Troubleshooting.md) and **Developer > Error Centre** |

## Next
[First-Time Setup](First_Time_Setup.md).

## Note for the drawing folder setting (V4.1 Updated)
Write `DRAWING_ALLOWED_ROOTS=D:\Factory Tantra\Ref PDF` **without quotes**. A space in the folder name is fine; double quotes can turn sequences such as `\t` into tab characters. Separate several roots with `;`. This Windows guide was reviewed but the installer was not executed on Windows by the author of this update.
