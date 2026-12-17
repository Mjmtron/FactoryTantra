# Installation Guide: Windows 11 server computer

For the factory computer that runs the server. Allow about 45 minutes. You do **not** need Node.js, React or Android Studio on this computer (the desktop app is already built inside the server package).
> **Status:** the application, database and runner behaviour were tested on Linux. The Windows steps (installer, service account, Task Scheduler, firewall, power) were written and reviewed but **not executed on Windows by the author**; follow [First-Time Setup](First_Time_Setup.md) and the test list in [Windows Service Management](../04_Technical/Windows_Service_Management.md) and report differences.

## 1. Prepare the computer
- Windows 11, administrator account, a fixed place for the computer, plugged in (a UPS is recommended), internet access for the installation.
- Put the drawing library on this computer, for example `D:\Factory Tantra\Ref PDF\<Company>\<Product>\...`.

## 2. Install the prerequisites
| Software | Notes |
|---|---|
| **Python 3.12** (python.org) | tick *Add python.exe to PATH* and choose **Install for all users** (so the service account can run it) |
| **PostgreSQL 16** (EnterpriseDB installer) | remember the `postgres` superuser password; keep port 5432; let it install as a Windows service (automatic start) |
| **Tailscale** (tailscale.com/download) | sign in with the factory's Tailscale account; enable *Run unattended* (start with Windows) |
| Chrome or Edge | to use the desktop app |

## 3. Install Factory Tantra
1. Extract `Factory_Tantra_V4.0_Server.zip` to a permanent folder, e.g. `C:\FactoryTantra\Factory_Server` (not Desktop/Downloads, no spaces needed but short is better).
2. Open PowerShell **as Administrator** in that folder and run:
   ```
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner" -Service
   ```
   It creates a virtual environment, installs the packages, writes `.env` with random secrets, creates the `factory_tantra` database and the `tantra` database user (asks the `postgres` password once), applies migrations, asks you for the **owner's password**, and (because of `-Service`) runs `install_service.ps1`: the start-up task, the dedicated account, backup task, firewall rule and power settings.
   Without `-Service`, run `.\scripts\install_service.ps1 -ConfigurePower` yourself later.
3. When it prints *READY*, open **http://localhost:8000/desktop/** and sign in as the owner.

## 4. Drawing library (optional now, recommended)
Edit `.env` and add the approved root (several roots separated by `;`):
```
DRAWING_ALLOWED_ROOTS=D:\Factory Tantra\Ref PDF
```
Re-run `install_service.ps1` (it gives the service account read access to the folder), then `restart_server.ps1`. In the app: *Drawing Vault > Browse Drawing Library*.

## 5. Tailscale for remote access
See [Tailscale Networking](../04_Technical/Tailscale_Networking.md).

## 6. Set the BIOS option
*Restore on AC Power Loss = Power On* (see [Windows Service Management](../04_Technical/Windows_Service_Management.md)).

## 7. Check
`.\scripts\server_status.ps1` (all green), `http://localhost:8000/status`, restart the computer once and confirm the server comes back without anyone logging in.

## Manual alternative (testing only)
Double-click `start_server.bat`: runs in a window, stops when the window closes, not for production.

## Uninstall
`.\scripts\uninstall_service.ps1` (data stays). To remove everything delete the folder and drop the database.

## Next
[First-Time Setup](First_Time_Setup.md).
