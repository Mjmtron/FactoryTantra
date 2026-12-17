# Developer Setup

## Backend
Requirements: Python 3.10+ (3.12 used), PostgreSQL 14+ (16 used).
```
cd Factory_Server
python -m venv .venv && .venv\Scripts\activate        # Linux: . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
# PostgreSQL (as the postgres superuser): a dev database and a test database
#   CREATE USER tantra WITH PASSWORD 'tantra_dev_pw' SUPERUSER;
#   CREATE DATABASE factory_tantra OWNER tantra;  CREATE DATABASE factory_tantra_test OWNER tantra;
copy .env.example .env      # set DATABASE_URL and SECRET_KEY
alembic upgrade head
python -m scripts.create_owner --username owner --full-name "Your Name"
python -m seed.sample_data   # optional demo data, password Demo@12345
uvicorn app.main:app --reload --port 8000
```
Or simply `py -3 run_server.py` (installs, creates the database and `.env`, migrates, asks for the owner). The test database is separate: `TEST_DATABASE_URL` (default `.../factory_tantra_test`); the test run **drops and recreates its schema**, so never point it at real data.

## Desktop frontend
Node.js 20+ (22 used). In the desktop source folder: `npm install`, then `npm run dev` (http://localhost:5173/desktop/, API proxied to 127.0.0.1:8000) or `npm run build`. Details: [Desktop Frontend](../04_Technical/Desktop_Frontend.md).

## Android
Flutter SDK + Android Studio; see [Android Architecture](../04_Technical/Android_Architecture.md) for the build steps and what was not verified.

## Useful commands
`python -m scripts.reset_account --list`, `python -m scripts.upgrade_rehearsal`, `python tools/gen_reference.py <dir>` (regenerates the reference docs), `python tools/make_help.py app/help/content/guides`, `python tools/build_guides_md.py app/help/content/guides <dir>`.
