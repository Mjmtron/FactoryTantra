# Factory Tantra V2.3 - Start Here

Factory Tantra is a self-hosted factory management system for a sheet-metal / laser-cutting factory: a **server**
(FastAPI + PostgreSQL) on the factory computer is the single source of truth, and a **mobile app** (Flutter, Android)
is used by the owner, administrators and employees. No cloud service, no subscription.

## New in V2.3 - Adaptive Workforce Intelligence
Read guides **34-41**: overview (34), XP calculation (35), skills (36), corrections and errors (37), employee / admin workflows (38), performance / achievements / dashboard (39), configuration (40), **upgrade from V2.2 (41, do the backup first)**. Honest status: server tested (233 tests), the app's Dart core type-checked and run live against the server (39 + 41 + 47 checks), **the 8 new Flutter screens not compiled** - run `flutter analyze` and `flutter test` first (guide 26).

## The three ZIP files

| ZIP | Contents | Use |
|---|---|---|
| `Factory_Server.zip` | Server source, 10 Alembic migrations, scripts, Docker files, 233 tests | Install first, on the factory computer |
| `Factory_Android_Studio_Project.zip` | Flutter project source (`lib/`, `test/`, `tool/`) | Run `tool/bootstrap`, build the APK |
| `Factory_Documentation.zip` | This manual (Markdown, PDF, DOCX, diagrams) | Reference |

## Order of work
1. Server: install Python 3.12 and PostgreSQL, then run **`start_server.bat`** (Windows) or **`./start_server.sh`** (Linux): it sets up everything that is missing, with no virtual environment needed (`04_Server_Installation_Guide`, section 0). Windows scripts and Docker were not tested.
2. The launcher asks you to create the owner account (or `python -m scripts.create_owner`).
3. Check `http://<server-ip>:8000/docs` from a phone on the factory Wi-Fi.
4. App: `03_Android_Installation_Guide` - `tool/bootstrap`, `flutter analyze`, `flutter test`, `flutter build apk`.
5. Sign in as owner, create departments, job titles and employees (Team tab).
6. Remote access and backups: `06_Network_VPN_Remote_Access`, `17_Backup_and_Restore`.

**iPhone users:** `31_iOS_App_with_Codemagic`. **Continuing in a new chat:** use `Factory_Tantra_Continuation.md` (delivered next to the three ZIPs).

## What V2.1 changed (short)
- Exactly three roles: **owner, admin, employee**. Supervisors were converted to employees by migration `0004`.
- Employee task preferences, availability, maximum active tasks, self-claiming of tasks, a new assignment engine.
- Sheet inventory by material, grade, thickness and sheet size (mm / kg), department issue and return, adjustments.
- Excel synchronisation: preview, decisions, approval, revision history, stable component identity, bulk editor.
- Process templates, order tree and dashboard, QR codes, drawing viewer, rework list, System Health, new reports.
- Forms keep what the user typed; the progress form can require the machine (owner switch).

## READ THIS: what was verified and what was not
**Verified by running** (details in `26_Testing_Report`): 163 server tests on real PostgreSQL 16; the original 41 and
new 47 live checks of the Dart core against a running server; Dart analysis of `lib/core`; migrations up, down and up;
backup -> destroy -> restore.
**NOT verified:** the Flutter UI could not be compiled here (no Flutter SDK is reachable). Every screen added or edited in
V2.1 is **unverified until you run `flutter analyze` and `flutter test`** on your machine - expect small fixes.
Also not verified: APK build, real phones, QR camera scanning, Windows scripts, Docker, real factory Wi-Fi/VPN.

## Guide index

- `01_System_Architecture` - System Architecture
- `02_Project_Folder_Structure` - Project Folder Structure
- `03_Android_Installation_Guide` - Installation Guide - Android Studio, Flutter and the Mobile App
- `04_Server_Installation_Guide` - Server Setup Guide (includes the Database Guide)
- `05_PostgreSQL_and_Migrations` - PostgreSQL Setup and Migrations
- `06_Network_VPN_Remote_Access` - Remote Access Guide
- `07_Roles_and_Permissions` - Roles and Permissions
- `08_Employee_Management_and_Task_Assignment` - Employee Management and Task Assignment
- `09_Inventory_Management` - Inventory Management
- `10_Material_Specifications_and_Sheet_Sizes` - Material Specifications and Sheet Sizes
- `11_Department_Consumption_Guide` - Department Consumption
- `12_Orders_Products_and_Process_Templates` - Orders, Products and Process Templates
- `13_Task_Assignment_Quick_Guide` - Task Assignment - Quick Guide
- `14_Excel_Import_Template` - Excel Import Template
- `15_Excel_Synchronisation_and_Revisions` - Excel Synchronisation and Revision Management
- `16_Offline_Operation_and_Connectivity` - Offline Operation and Connectivity
- `17_Backup_and_Restore` - Backup and Recovery Guide
- `18_Server_Operations_Commands` - Factory Tantra - Server Operations Guide
- `19_Security_Guide` - Security Guide
- `20_Deployment_and_Updates` - Deployment Guide
- `21_API_Documentation` - API Documentation
- `22_Database_Schema` - Database Schema
- `23_Developer_Notes` - Developer Notes
- `24_Feature_Modification_Guide` - Feature Modification Guide
- `25_Troubleshooting_Guide` - Troubleshooting Guide
- `26_Testing_Report` - Testing Report (V2.1)
- `27_Version_History` - Version History
- `28_Known_Limitations_and_Roadmap` - Known Limitations
- `31_iOS_App_with_Codemagic` - Getting the iOS App with Codemagic
- `32_Cleanup_Messages_and_Removals` - Weekly clean-up, message edit / unsend, removing orders / departments / machines / stock (V2.2)
- `33_Manual_SQL_Insert_and_Remove_Data` - Opening psql / pgAdmin with the password, inserting, editing and removing data by hand, and undoing mistakes (V2.2)
