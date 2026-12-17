# Remove old server files before installing the update (Windows)

Keep: the PostgreSQL database, `.env`, and `storage\` (drawings, uploads, backups). Never uninstall PostgreSQL.

1. Tell users to stop working. Open PowerShell **as Administrator** in the old `Factory_Server` folder.
2. Back up: `powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1`
3. Copy the new zip from `storage\backups`, plus `.env` and `storage\`, to another drive. Open the copy to check it.
4. Stop and unregister: `powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_service.ps1`
5. **Rename** the folder to `Factory_Server_OLD` (do not delete yet).
6. Extract the new files to the original `Factory_Server` path. Copy `.env` and `storage\` from the old folder into it.
7. In the new folder, follow your Windows Server Guide's update steps (install requirements, run `alembic upgrade head`, install the service).
8. Check login, old orders and drawings. After a few days of normal use, delete `Factory_Server_OLD`.

If step 7 stops on duplicate company names, rename those companies in the old app and retry.
If something fails after the database was upgraded, restore the step 2 backup before going back to the old folder.

These steps have not been run on a Windows machine.
