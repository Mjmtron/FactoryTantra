# Developer Guide

For the person who maintains the server: diagnostics, backups, restarts, versions.

> This guide is generated from the in-app Help Centre content (`app/help/content/guides`), so the app and this document always agree. Help Centre version 4.0.0.

## Contents

- [Developer Guide: start here](#developer-guide-start-here)
- [API Explorer](#api-explorer)
- [Backups, verification and restore](#backups-verification-and-restore)
- [Developer Console: health and diagnosing problems](#developer-console-health-and-diagnosing-problems)
- [Drawing scanner diagnostics](#drawing-scanner-diagnostics)
- [Error Centre](#error-centre)
- [Notifications](#notifications)
- [Opening Factory Tantra from outside the factory](#opening-factory-tantra-from-outside-the-factory)
- [Restarting the backend service](#restarting-the-backend-service)
- [Settings and password](#settings-and-password)
- [Versions and updating](#versions-and-updating)

## Developer Guide: start here

Maintain and diagnose the server from a phone or a computer.

### 1. What the Developer role is

A technical role. It can see health, errors, routes, database structure, network state and run controlled maintenance. It has **no** access to finance, prices or editing orders.

### 2. Safe versus destructive

**Safe (read-only):** Overview, Error Centre, API Explorer (GET only), Database, Network, Versions, health and integrity checks, log view.
**Controlled (confirmation + audit log):** Trigger backup, Restart backend service. Database restore is not available in the app on purpose.

### 3. Your own account

Every developer has a personal account with a strong password. Never share a login: every privileged action is recorded under the signed-in name.

Related: Developer Console: health and diagnosing problems, Error Centre, Backups, verification and restore, Restarting the backend service

## API Explorer

Listing routes and probing them safely.

### 1. Routes

Lists every registered endpoint with methods and descriptions; type to filter.

### 2. Probe

**Send GET** calls an endpoint as **you**. You see status code, time and a redacted preview. Endpoints your role may not use answer 403: that is the permission system working. Only GET is possible and sign-in, file and the Developer endpoints themselves cannot be probed.

Related: Developer Console: health and diagnosing problems

## Backups, verification and restore

How backups work and how to restore.

### 1. Trigger a backup

**Maintenance > Trigger backup**: give a reason and type BACKUP. The backup is created and verified, and the action is audited.

### 2. History

The Backup history table shows each backup, size and whether it verified.

### 3. Restore

Restoring replaces the database, so it is done on the server computer, not through the app: stop the server, run the documented restore command with its confirmation flag (it first takes a safety backup), then start the server. Always verify the backup first. See the Backup and Restore guide in the documentation.

Related: Restarting the backend service

## Developer Console: health and diagnosing problems

The Overview, Database and Network tabs.

### 1. Overview

Shows backend and PostgreSQL status, CPU, memory, disk, server uptime, last good health check and background tasks. All values are read from the server, nothing is simulated.

### 2. Emergency diagnostics

A list of findings with what to do: PostgreSQL unavailable, disk space warning, failing background tasks, no recent backup, recent error bursts, Tailscale disconnected, drawing folder unreachable.

### 3. Database tab

Connection, size, table list with row counts, migration history, current schema version, last valid backup and integrity checks. It is read-only; there is no SQL console.

### 4. Network tab

Shows Tailscale state only when the Tailscale client on the server answers. Otherwise it says *unknown* and why: it never guesses. Remember Tailscale connectivity is not the same as Factory Tantra authorisation.

### 5. If you cannot sign in at all

Open `/status` on the server address in a browser. It answers without a login: backend *ok* and database *ok/unavailable*.

Related: Error Centre, API Explorer, Backups, verification and restore

## Drawing scanner diagnostics

Checking the background drawing scan.

### 1. Check

**Maintenance > Drawing scanner** shows scan interval, the task state, each folder's last scan and error, and file counts by status. A folder error usually means the drive is offline or the service account cannot read it.

Related: Developer Console: health and diagnosing problems

## Error Centre

Finding and reading server errors.

### 1. What is recorded

Unhandled server errors, HTTP 5xx responses, database errors, background task failures (including the drawing scan) with time, category, request ID and a diagnostic traceback.

### 2. Request ID

Every response carries an `X-Request-ID`. A user who reports a failure can give you the ID shown on the error screen; search for it here.

### 3. Safe to read

Passwords, tokens, secrets, e-mail and phone-like text and directory names are removed before anything is stored.

Related: Developer Console: health and diagnosing problems

## Notifications

Messages from the system and from your team.

### 1. Read them

Open **Notifications**. Unread messages are shown first; use **Mark all read** to clear the count.

## Opening Factory Tantra from outside the factory

Tailscale and sign-in explained.

### 1. Install Tailscale once

Install Tailscale on your computer or phone and sign in to the same Tailscale account (tailnet) as the factory server.

### 2. Open the address

In Chrome or Edge open the address your developer gave you (the server's Tailscale name or IP, followed by `/desktop/`). You do not install anything else.

### 3. Two separate locks

**Tailscale** decides whether your device can reach the server. **Your Factory Tantra login** decides what you may see. A device on Tailscale is never signed in automatically.

### 4. If it does not open

Check that Tailscale shows *Connected* on your device, that the factory computer is switched on and online, then try again. If it still fails tell the developer: the server may be off.

Related: Developer Guide: start here

## Restarting the backend service

When and how.

### 1. Before you restart

Restarting interrupts everyone for a short time. Prefer a quiet moment. It is only enabled when the server runs as the installed Windows service (setting `ALLOW_SERVICE_RESTART=true`), because the service starts it again.

### 2. Do it

**Maintenance > Restart backend service**, enter a reason (at least 5 characters), type RESTART, confirm. The action is audited.

### 3. If the button says disabled

The server is not running under the service. Restart it from the server computer with `restart_server.ps1`.

Related: Developer Console: health and diagnosing problems

## Settings and password

Theme, password and automatic assignment.

### 1. Change your password

Open **Settings**, enter the current and a new password (at least 8 characters). Developer accounts need 12 or more with letters and digits.

### 2. Light or dark theme

Use the sun/moon button at the top right or **Settings**.

## Versions and updating

What is installed and how updates work.

### 1. Versions tab

Backend, desktop frontend, database schema, installation version and last upgrade, plus app versions seen since the server started.

### 2. Updates

There is no online update service. Updates are installed manually from a release package; the Update and Upgrade guide lists the steps (back up first).

Related: Backups, verification and restore

