# Factory Tantra V4.3 - Security assessment and remediation report

**Scope and method.** Code review of the V4.1 server (FastAPI + PostgreSQL), the desktop app (React/TypeScript), the Android app (Flutter) and the Windows scripts; automated tools (`bandit`, `pip-audit`); and 31 safe attack tests (`tests/test_v43_security.py`) run against an isolated **test** database. No production data was touched, no denial-of-service test was run, nothing persistent was installed. Credentials are not reproduced here.

**Result in one paragraph.** No critical vulnerability was found in the application's authentication or authorization: all 343 endpoints require a login (except 7 intended public ones), forged/expired/unsigned tokens are rejected, employees and admins could not escalate privileges, financial data stayed owner-only, uploads and drawing paths resisted traversal and injection. **12 findings** were recorded (below): **11 were fixed**, mostly hardening of defaults and operational scripts, and 1 is informational and unchanged. 6 residual risks / coverage limits are listed in section 3.

## 1. Findings
Severity scale: Critical / High / Medium / Low / Informational. "Regression test" = a test that passes after the fix. **Honesty note on evidence:** the unsafe behaviour was *demonstrated before the fix* by a command for S-1 (`/docs` and `/openapi.json` answered 200 without a login), S-5 (`pip-audit` report) and S-9 (the PowerShell parser rejected both scripts). The others (S-2, S-3, S-4, S-6, S-7, S-8, S-10, S-11) were identified by reading the code and the regression tests were written together with the fixes, so they were **not** shown failing first; S-6 and S-8 are only syntax-checked because they are Windows scripts.

| ID | Name | Severity | Location | Fixed? | Regression test |
|---|---|---|---|---|---|
| S-1 | API map and Swagger UI open to anyone who can reach the server | Low | `app/main.py` (`/docs`, `/openapi.json`) | Yes - off by default (`ENABLE_API_DOCS`) | `test_secure_defaults` |
| S-2 | No startup guard against the placeholder `SECRET_KEY` | High if misconfigured (Low on the normal install path, which generates a random key) | `app/core/config.py`, `app/main.py` | Yes - server refuses to start with a placeholder or <32-char key | `test_placeholder_or_short_secret_key_refuses_to_start` |
| S-3 | Download served with the uploader's `Content-Type` | Medium | `app/api/files.py` | Yes - type from stored extension, `nosniff`, CSP `sandbox`, attachment | `test_uploads_are_type_checked_and_downloads_cannot_run_script` |
| S-4 | CORS default `*` | Low | `app/core/config.py`, `.env.example` | Yes - localhost dev origins only | `test_secure_defaults` |
| S-5 | Dependencies with known advisories: `python-jose 3.5.0`, `ecdsa 0.19.2` | Low (not exploitable here: shared-secret HS256, algorithm pinned, ecdsa unused) | `requirements.txt`, `app/core/security.py` | Yes - replaced by `PyJWT 2.15.0`, `exp`/`sub` required; `pip-audit`: no known vulnerabilities | all token tests in `test_v43_security`, `test_auth` |
| S-6 | Firewall rule also allowed the whole factory LAN/Wi-Fi | Medium (contradicts the policy that workers must not reach the server over factory Wi-Fi) | `scripts/install_service.ps1` | Yes - Tailscale-only; `-AllowLocalNetwork` is opt-in | none possible on Linux (PowerShell parse check only) |
| S-7 | Audit log editable/deletable at database level | Medium | DB table `audit_logs` | Yes - migration `0026` trigger: UPDATE never, DELETE only inside a retention run | `test_audit_log_is_append_only_in_the_database` + migration round-trip |
| S-8 | `restore.ps1` replaced data without asking | Medium (accidental data loss) | `scripts/restore.ps1` | Yes - must type `RESTORE`; safety backup first | parse check |
| S-9 | `backup.ps1` / `restore.ps1` had a PowerShell syntax defect and would have failed | Medium (a failing backup is a security control failing silently) | `scripts/backup.ps1`, `restore.ps1` | Yes | parse check of all 17 scripts: 0 errors |
| S-10 | Deleting a department silently removed it from employees | Low (business logic) | `app/api/users.py` | Yes - 409 `department_has_employees`: reassign or confirm | `test_v43_job_titles`, `test_v22` |
| S-11 | Job-title deletion ignored additional titles | Low | `app/api/jobtitles.py` | Yes - deletion-check endpoint | `test_v43_job_titles` |
| S-12 | Traffic is plain HTTP inside Tailscale; no certificate pinning in the app | Informational | Android/desktop clients | Not changed: Tailscale (WireGuard) encrypts the tunnel. This is one more reason S-6 matters: on a LAN the traffic would be unencrypted. | - |

### Detail for the most important ones
**S-2 SECRET_KEY.** *Explanation:* tokens are signed with `SECRET_KEY`; anyone who knows it can mint a valid token for any account (including owner). The shipped default and `.env.example` value is the public string `CHANGE_ME_IN_PRODUCTION`. `run_server.py`/`install.ps1` replace it with a random value, but a service, Docker or direct `uvicorn` start would not. *Safe reproduction:* start the app with `SECRET_KEY` unset in a test environment; V4.1 started silently, V4.3 stops with a clear message. *Fix:* `check_secret_key()` in the startup hook. *Residual:* a long key that is leaked (e.g. committed to Git) is still a full compromise: keep `.env` private.

**S-3 Content-Type.** *Impact:* a user allowed to attach files could label a `.txt` as `text/html`; an admin opening the link could run script in the app's origin. Allowed extensions already exclude HTML/SVG and magic bytes are checked, which is why this was Medium, not High. *Fix:* the response type comes from a fixed map by extension; everything else downloads as `application/octet-stream`.

**S-7 Audit log.** *Impact:* with database access (or a future bug) history could be rewritten without a trace; production logs and XP already had such triggers, the audit trail did not. *Fix and test:* trigger `trg_audit_logs_append_only`; the test proves `UPDATE`/`DELETE` raise errors and the row count is unchanged. Migration 0026 was applied and rolled back on a scratch database containing a user, an employee and an audit row: all rows survived `0023 -> 0026 -> 0023 -> 0026`.

## 2. What was tested and held (no finding)
- **Authentication:** all 343 routes without a token return 401 except the 7 public ones; `alg=none`, wrong key, the placeholder key, wrong algorithm (HS512), expired, missing `exp`/`sub`, refresh-as-access, tampered payload, empty and `null` bearer: all 401. Deactivating an account kills its live token at once. Failed login gives the same answer for a wrong password and an unknown user (no user enumeration). Passwords are bcrypt-hashed; an account locks after repeated failed logins and then refuses even the right password (existing `test_auth.py::test_lockout_after_repeated_failures`).
- **Authorization:** an employee cannot change his own role/status/permissions/password, cannot create accounts, change roles, award XP, switch production participation, or assign himself work; an admin cannot become owner or grant owner-only permissions; a developer cannot read financial endpoints or grant finance permissions; only the owner assigns owner/admin/developer roles. Employees get 403 on every order-modifying route (sweep of all `/orders`, `/suborders`, `/components`, `/import`, `/excel` mutations).
- **Business logic:** another employee cannot update, undo, re-assign or release someone else's task, undo or claim; undo cannot cross a newer update (conflict 409); duplicate claims are idempotent; claim limits hold.
- **Financial data:** profitability, revenue/expense and stock valuation return 403 to employee, admin and developer; prices never appear in employee/admin inventory payloads.
- **Injection / validation:** `' OR 1=1 --`, `DROP TABLE`, `UNION SELECT` strings in every search box return normal results, never data from other tables; malformed JSON gives 422; 20,000-character queries are handled; errors do not contain stack traces.
- **Files / drawings:** `.html`, `.svg`, a PDF with HTML content, path-traversal file names, and 8 traversal payloads against the drawing-folder browser (`../..`, `..\\..`, UNC, drive letters, `%2e%2e`) were refused or neutralised. Stored names are random; extension and magic bytes are checked.
- **Static analysis:** `bandit`: 1 medium and 8 low, all reviewed. B608 (`devtools.py`) builds SQL from table names read from the catalogue and quotes them; B105 are variable names containing "token"; B603/B607 call `pg_restore` / the Tailscale client with fixed argument lists (no shell) on files the server itself made; `z.extract("db.dump", ...)` uses a constant member name (no zip-slip).
- **Infrastructure (reading the scripts):** PostgreSQL is not published by `docker-compose.yml` and the installer keeps it local; the service runs as a low-privilege account with no interactive or Remote-Desktop logon; folder permissions are read-only except `storage\`.
- **Mobile/desktop clients:** Android tokens are kept in `flutter_secure_storage`; the desktop keeps no token in browser storage (access token in memory, refresh token in an HttpOnly `SameSite=Strict` cookie); no hard-coded credentials or API keys were found in either source tree; no debug printing of tokens.

## 3. Residual risks and what was NOT assessed
1. **Windows scripts were not executed** (parse-checked only). The firewall change (S-6) and the launcher/update scripts must be tested on the server (`Windows_Server_Guide.md` section 18).
2. **No dynamic scanner and no real penetration test** was run (no OWASP ZAP/Burp); only the safe tests listed. A real person-led test before opening the system to the outside is advisable.
3. **Android app was not built, run or dynamically tested.** Not reviewed: the native `android/` project (not in the package), root/jailbreak handling, screenshot protection, backup flags. There is **no certificate pinning** (S-12); security relies on Tailscale.
4. **Physical and Windows security** (BitLocker, local administrator accounts, patch level of the PC) are outside the code. A stolen or unattended server PC exposes `.env` and the database. Backups are plain zip files: protect the copy.
5. **Rate limiting** of the API in general (not the login lock-out, which is tested) was not measured; no denial-of-service test was performed, by design.
6. Task transfers and XP manipulation were tested only for the paths in section 2 (author-only edits, no self-assign, owner-only XP adjustment); shared-task contribution editing by participants was not attacked in depth.

## 4. How to re-run the checks
```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_v43_security.py -q          # 31 attack/regression tests
.\.venv\Scripts\python.exe -m pip install pip-audit bandit
.\.venv\Scripts\pip-audit.exe -r requirements.txt                              # dependency advisories
.\.venv\Scripts\bandit.exe -r app -ll                                           # static analysis, medium and above
```
