# Project Structure

```
Factory_Tantra_V4.0_COMPLETE/
  Factory_Tantra_V4.0_Server.zip          backend + desktop build + Windows scripts + tests
  Factory_Tantra_V4.0_Android.zip         Flutter project
  Factory_Tantra_V4.0_Desktop_Source.zip  React source
  Factory_Tantra_V4.0_Documentation.zip   this documentation

Factory_Server/
  app/
    main.py                 app wiring, middleware, background tasks, /desktop hosting
    api/                    HTTP layer + permission checks (one module per area; developer.py, help.py are V4.0)
    services/               business rules (devtools.py, drawing_library.py are V4.0)
    models/                 SQLAlchemy models (auth, orders, drawings, system, inventory, ...)
    core/                   config, db, security, permissions, version
    help/content/           guides/*.json, tutorials/*.json (shared Help Centre library)
    web/desktop/            React production build   |  web/owner/ old Owner Console
  migrations/versions/      Alembic (head 0017)
  scripts/                  backup/restore/reset_account/..., Windows service scripts
  seed/                     optional demo data
  tests/                    pytest suites (test_v4_*.py are V4.0)
  tools/                    help/doc generators
  run_server.py             one-command install/start
```
Layering rule: `api` (HTTP + permissions) -> `services` (rules) -> `models` -> PostgreSQL. Business rules never live in the API layer or the UI.

Desktop source: `src/lib`, `src/components`, `src/pages`, `src/test`, `e2e/`. Android: `lib/` (features, core, sync/offline), `test/`.
