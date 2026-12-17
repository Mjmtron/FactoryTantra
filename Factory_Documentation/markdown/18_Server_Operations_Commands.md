

## V3.0 commands
| Task | Command |
|---|---|
| Rehearse an upgrade on a copy | `python -m scripts.upgrade_rehearsal` |
| Backup (verified, mirrored if configured) | `python -m scripts.backup` |
| Re-index drawings now | `POST /drawings/scan` (admin) |
| Storage dashboard / clean-up preview | `GET /storage/dashboard`, `POST /storage/cleanup` |
| Regenerate API reference and diagrams | `python -m scripts.gen_docs docs/generated` |
