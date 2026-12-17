# Employee Guide

For factory workers: sign in, find your work, update it, report problems.

> This guide is generated from the in-app Help Centre content (`app/help/content/guides`), so the app and this document always agree. Help Centre version 4.0.0.

## Contents

- [Employee Guide: start here](#employee-guide-start-here)
- [Finding and doing your tasks](#finding-and-doing-your-tasks)
- [Logging in](#logging-in)
- [Notifications](#notifications)
- [Scanning QR labels](#scanning-qr-labels)
- [Settings and password](#settings-and-password)
- [Working offline and synchronising](#working-offline-and-synchronising)
- [XP, levels and achievements](#xp-levels-and-achievements)

## Employee Guide: start here

Simple steps for your daily work.

> *Described from the application's source code; not executed on a device in the V4.0 build environment.*

### 1. Your job in the app

See the work given to you, do it, tell the app how many pieces you finished, and tell your supervisor about any problem.

### 2. Where to start

After you sign in you land on **My Work**. Your tasks are listed there.

Related: Logging in, Finding and doing your tasks, Working offline and synchronising

## Finding and doing your tasks

The task list, starting work, updating pieces and reporting problems.

### 1. Your tasks

**My Work** lists each task with the process (for example Laser), the part, how many are done and how many are left.

### 2. Claim work

If **Available work** is shown, **Claim** takes a task for yourself when you are allowed to.

### 3. Start

Press **Start** when you begin. A task that cannot start yet says why (for example the earlier step is not finished).

### 4. Update progress

Press **Update progress**, enter the pieces finished since your last update and any rejected pieces, add a short note if useful, then **Save**. Enter only the new pieces, not the running total.

### 5. Open the drawing

Press **Open drawing** to see the PDF for the part.

### 6. Report a problem

Press **Report a problem**, choose quality, material, drawing, safety or other, describe it and send. Your supervisor is told.

Related: XP, levels and achievements, Working offline and synchronising

## Logging in

First sign-in on the phone.

> *Described from the application's source code; not executed on a device in the V4.0 build environment.*

### 1. First time only: the server address

The app asks for the server address once. Your supervisor or developer gives it to you. Your phone must be connected to Tailscale if you are outside the factory network.

### 2. Sign in

Enter your username and password. If the app says the account is locked or deactivated, ask your supervisor.

### 3. Change the temporary password

If you are asked to choose a new password, do it now.

Related: Finding and doing your tasks

## Notifications

Messages from the system and from your team.

### 1. Read them

Open **Notifications**. Unread messages are shown first; use **Mark all read** to clear the count.

## Scanning QR labels

Open a part by scanning its label.

> *Described from the application's source code; not executed on a device in the V4.0 build environment.*

### 1. Scan

In the phone app use the scan screen and point the camera at the label. The part and its task open. If the label cannot be read, ask your supervisor to print it again.

Related: Finding and doing your tasks

## Settings and password

Theme, password and automatic assignment.

### 1. Change your password

Open **Settings**, enter the current and a new password (at least 8 characters). Developer accounts need 12 or more with letters and digits.

### 2. Light or dark theme

Use the sun/moon button at the top right or **Settings**.

## Working offline and synchronising

What happens without a connection.

> *Described from the application's source code; not executed on a device in the V4.0 build environment.*

### 1. It keeps working

The phone app stores your updates on the phone when there is no connection.

### 2. Synchronising

When the connection returns the app sends the saved updates by itself. Each update is sent only once even if the connection drops in the middle. The sync status screen shows what is waiting.

### 3. The desktop needs a connection

The desktop web page does not work offline; use the phone app if the network is unreliable.

Related: Finding and doing your tasks

## XP, levels and achievements

How your effort is recognised.

> *Described from the application's source code; not executed on a device in the V4.0 build environment.*

### 1. XP and level

Good finished work earns XP and raises your level. Your level and XP show on **My Work** (desktop) and in the app's profile.

### 2. Achievements and leaderboard

Achievements are earned for milestones. The leaderboard compares XP between employees. Owners and developers do not earn XP.

Related: Finding and doing your tasks


---
## V4.1: shared work (what is new for you)
* Work belongs to the **department**, not to one person. Open **My Work**: your tasks are on top, the department's open work is below ("3 working" means colleagues are on it).
* **Take** or **Join** a task, or just update it: the first update puts you on it. If a colleague is absent you continue their task; whoever logs the last pieces finishes it.
* **TEAM / Team & history** shows who did what. **Share** brings in a colleague. There is no "leave": your work stays on record.
* **XP:** every person who logged work on a stage gets their share of the stage XP, even if someone else finished it. XP above the daily cap is not lost: it is paid on the next days ("Coming" on the XP card).
* **Drawings:** press **Open drawing** on any task of your department to see the part's PDF.
