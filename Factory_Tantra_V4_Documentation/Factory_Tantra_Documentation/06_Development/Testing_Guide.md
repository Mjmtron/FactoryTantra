# Testing Guide

## Backend (pytest, real PostgreSQL)
```
pip install -r requirements-dev.txt
python -m pytest -q tests            # whole suite (about 5 minutes)
python -m pytest -q tests/test_v4_developer.py tests/test_v4_employees.py tests/test_v4_drawing_library.py tests/test_v4_desktop_help.py
```
The suite builds its schema from the real Alembic migrations in a dedicated database (`TEST_DATABASE_URL`, default `factory_tantra_test`); never use real data. V4.0 suites: `test_v4_developer.py` (role, APIs, redaction, probe, confirmations, audit), `test_v4_employees.py` (deactivate/reactivate/archive/delete, last owner, developer passwords, migration 0017 round trip), `test_v4_drawing_library.py` (browser, aliases, hierarchy matching, scan status), `test_v4_desktop_help.py` (desktop hosting, CSP, traversal, web sign-in for all roles, logout CSRF, help API filtering, content integrity). Tests that checked V3.1 constants (role count, version, schema head, browser gate) were updated deliberately.

## Desktop unit tests
`npm test` (Vitest + Testing Library): permission -> navigation, API client (bearer, one refresh on 401 with CSRF header, logout header, error mapping), Markdown safety, DataTable.

## Desktop browser end-to-end (real Chromium)
`pip install playwright && playwright install chromium`, start a server with demo data, then
`BASE=http://127.0.0.1:8000 python3 e2e/e2e_desktop.py`. Required data: `e2e/E2E_NOTES.md`. 18 scenarios: sign-in errors, redirect, cookie flags and session lifecycle, owner/admin/employee/developer navigation and refusals, developer tabs and confirmation dialog, Excel import (error blocks commit, corrected file commits, re-import adds nothing), drawing vault (browse, register, scan, status, aliases), employee lifecycle, help centre (contextual help, search, role filtering, tutorials), tutorial dismissal, employee My Work, theme/responsive menu, API error state.

## Android
`flutter pub get && flutter analyze && flutter test`. Not run in the V4.0 build environment (no Flutter SDK): see [Known Limitations](../08_Reports/Known_Limitations.md).

## What was NOT automated
Windows service start at boot and recovery, Tailscale connectivity and Serve, the Android app on a device, cross-device sync between a real phone and the desktop, restore onto a clean machine. They have manual checklists in [Release Checklist](Release_Checklist.md). **Never report a test as passed unless it was executed.**

Latest numbers: [Test Report](../08_Reports/V4_0_Test_Report.md).
