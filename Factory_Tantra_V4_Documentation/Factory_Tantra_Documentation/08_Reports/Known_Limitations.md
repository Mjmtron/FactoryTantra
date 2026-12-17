# Known Limitations (V4.0)

## Not verified in the build environment (read before going live)
1. **Windows start-up.** `install_service.ps1`, `uninstall_service.ps1`, `start_server.ps1`, `stop_server.ps1`, `restart_server.ps1`, `server_status.ps1`, `health_check.ps1`, the dedicated account (`secedit` rights), Task Scheduler registration, firewall rule and power settings were written and reviewed but **never executed** (no Windows/PowerShell available). Run the test list in [Windows Service Management](../04_Technical/Windows_Service_Management.md). If the account approach fails use `-UseSystemAccount`.
2. **Reboot and recovery on Windows** (service starts at boot, recovers after an intentional failure) are untested; the Python supervisor behind them is tested on Linux. The Windows variant of the lock (`msvcrt`) and Ctrl-Break shutdown are unexercised.
3. **Android V4.0 code** (Developer Mode, Help Centre, login status check, role handling, version headers) was never compiled, analysed or run. The V3.1 code base is unchanged otherwise. Android offline sync with the V4.0 server and cross-device sync with a real phone were not tested (the phone side was simulated with the same HTTP API).
4. **Tailscale.** Installation steps, MagicDNS/HTTPS prerequisites and `tailscale serve` were not run. The server correctly treats a TLS-terminating proxy's `X-Forwarded-Proto` (tested with a simulated header). Whether the owner can connect remotely is unverified.
5. **Windows drive-letter drawing paths** (`D:\...`) were not tested; folder logic is path-generic and was tested with Linux paths.
6. `ALLOW_SERVICE_RESTART` works only under the supervisor (tested with the runner); otherwise the button refuses by design.

## By design
- No database restore through the app or API (command line only, with safety backup).
- No SQL console, no filesystem browsing beyond approved drawing roots, no environment variables or secrets exposed.
- No online update feed; updates are manual from a release package.
- Developer role cannot see finance or edit orders. Owner and admin do not receive `dev.*` automatically.

## Functional limits
- Desktop screens for Departments, Sheet Management, Machines, Quality Control, Production Workflow, Reports, Profitability, Storage, Audit Logs are **read-only tables** built from live API data; editing, stage-update screens, inspection recording and QR scanning remain in the phone app/API. Desktop needs a live connection (no offline mode).
- Excel import is all-or-nothing: any error row blocks the whole import (V3.1 rule, now stated in the UI).
- Drawing Vault: no OCR; revision text is guessed and needs confirmation; no automatic notification when a revision arrives; the revision used is not stored on each production entry.
- The Developer "Network" tab shows the last login on any device, not the last remote connection (the server does not record the network path).
- Rate limits and the WebSocket hub are in memory: run one backend process. No two-factor authentication. Help guides marked *source-reviewed* (employee/phone topics) were not run on a device.
- The desktop bundle is a single 745 kB chunk (216 kB gzipped); acceptable for LAN/Tailscale use.
- Edge case from V3.1: a stage completed and later given a new part gets no second completion/handover event.
