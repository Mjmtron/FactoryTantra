# Test data the browser tests expect
- Server running with the demo data: `python -m seed.sample_data` (users `admin1`, `laser1`, ... password `Demo@12345`).
- An owner `owner` / `Owner@12345!` and a developer `dev1` / `DevPassw0rd!2026` (create with `scripts/create_owner.py` and the Users API or a DB script).
- `DRAWING_ALLOWED_ROOTS` pointing at a folder that contains `Ref PDF/<company>/<product>/.../*.pdf`.
- Two Excel files: `e2e_import.xlsx` (header row + 2 valid parts + 1 row with a non-numeric quantity) and `e2e_import_ok.xlsx` (the 2 valid parts). Paths via env `IMPORT_XLSX`, `IMPORT_XLSX_OK`.
The scenarios are re-runnable: names that must be unique (aliases) include a timestamp.
