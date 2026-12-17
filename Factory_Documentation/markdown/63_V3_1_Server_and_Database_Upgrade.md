# 63. Server and database upgrade to V3.1 (migration 0016)

1. **Back up first**: `python -m scripts.backup` (or the Storage Guardian "Backup now").
2. Stop the server, replace the program files with `Factory_Tantra_V3.1_Server.zip` (keep `.env` and `storage/`), `pip install -r requirements.txt` (no new runtime dependency; `opencv-python-headless` is optional and only used by one test).
3. `alembic upgrade head` (or just start `python run_server.py`). Head becomes **0016**. Additive only; nothing is dropped or rewritten:
   `order_events`, `order_xp_awards`, `part_labels`, `inspections` (append-only trigger); `notifications.group_key/group_count/updated_at/event_key` + unique `(user_id,event_key)`; `drawing_folders.label/order_id/path_key/last_verified_at/verify_state`; `processes.config.update_mode` filled for standard stages where unset.
4. New permissions `inspection.record`, `labels.print` are granted to the admin role once (`grants_v10`). Grant them to other roles in the owner console if needed.
5. Optional `.env`: `DRAWING_ALLOWED_ROOTS`, `DRAWING_CHECK_TIMEOUT_S`.
6. **XP mode:** if your database never set `xp_mode`, the default is now `order`. To keep the old per-piece XP: `PUT /xp/mode {"mode":"legacy"}`. Existing XP history is untouched either way.
7. Verify: `GET /system/health` shows version 3.1.1 and migration 0016.
Rollback: `alembic downgrade 0015` removes the new tables/columns (the `update_mode` config values stay; harmless). Restore the backup if anything else looks wrong.
