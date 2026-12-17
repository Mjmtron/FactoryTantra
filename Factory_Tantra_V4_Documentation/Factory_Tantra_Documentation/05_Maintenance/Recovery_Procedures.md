# Recovery Procedures

| Situation | Do this |
|---|---|
| **Server computer off / power cut** | Nothing to repair: the server and PostgreSQL start with Windows (see [Windows Service Management](../04_Technical/Windows_Service_Management.md)). Phones keep recording production offline and sync when it is back. Enable *restore power on AC loss* in the BIOS so it restarts by itself after a power cut. Remote access is impossible while the computer is off. |
| **Backend not responding, computer on** | `server_status.ps1`; read `storage\logs`; `restart_server.ps1`. From a phone: `/status` to see whether the database or the backend is the problem. |
| **PostgreSQL stopped** | Start the service (Services > postgresql). Check disk space first (a full disk stops PostgreSQL). The backend retries database connections; no restart of the backend is normally needed. |
| **Disk full** | Storage Management: clean-up preview then run; move old backups to another drive; never delete `db`/`pg_wal` files by hand. |
| **Tailscale disconnected** | Open Tailscale on the server and reconnect; check the internet link. Local use at the factory is unaffected. |
| **Bad data change / wrong import** | Excel imports are all-or-nothing and revisions never reset completed production; fix with a corrected import. For anything larger restore a verified backup (see [Backup and Restore](Backup_and_Restore.md)). |
| **Corrupt or lost database** | Install the server on this or another PC, copy the latest verified backup to `storage\backups`, `python -m scripts.restore <zip> --yes`, start. |
| **Server computer dead** | Install on another PC, restore the latest backup (from the second location), give it the same fixed IP/Tailscale name or update the apps' server address. Phones' offline queues sync afterwards. |
| **Lost owner password** | `python -m scripts.reset_account --username owner --set-password` on the server. |
| **Locked-out developer** | Owner resets the account (Employees) or uses `scripts.reset_account`. |
| **Failed upgrade** | See "Rolling back" in [Update and Upgrade](Update_and_Upgrade.md). |

**No backup, disk destroyed = data lost.** That is why backups must be copied off the computer.
