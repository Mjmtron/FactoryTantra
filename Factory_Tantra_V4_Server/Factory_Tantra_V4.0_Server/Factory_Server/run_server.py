#!/usr/bin/env python3
"""Factory Tantra - one-command server launcher. Works with plain system Python (no virtual environment needed).

    python run_server.py                 first start AND every later start: does whatever is missing, then runs the server
    python run_server.py --check         only diagnose (changes nothing, does not start the server)
    python run_server.py --port 8000 --host 0.0.0.0

What it does, in order (each step is skipped when it is already done):
  1. checks the Python version and installs missing packages (pip; retries for "externally managed" Linux Pythons)
  2. creates .env with a random secret key and database password (only when .env is missing or still has the placeholders)
  3. connects to PostgreSQL; if the user / database do not exist it creates them (needs the PostgreSQL admin password once)
  4. applies the database migrations (never deletes data; an existing database is backed up first when pg_dump is available)
  5. creates the owner account when there is none
  6. starts the server and prints the address to type into the phone app

Unattended use (service, scripts): set TANTRA_ADMIN_URL, TANTRA_OWNER_USER, TANTRA_OWNER_NAME, TANTRA_OWNER_PASSWORD.
"""
import argparse
import getpass
import importlib
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

# import name -> pip name
REQUIRED = {
    "fastapi": "fastapi", "uvicorn": "uvicorn", "sqlalchemy": "sqlalchemy", "alembic": "alembic", "psycopg": "psycopg[binary]",
    "pydantic_settings": "pydantic-settings", "passlib": "passlib", "bcrypt": "bcrypt", "jose": "python-jose",
    "multipart": "python-multipart", "openpyxl": "openpyxl", "reportlab": "reportlab", "slowapi": "slowapi",
    "websockets": "websockets", "xlrd": "xlrd", "segno": "segno", "fitz": "pymupdf",
}
PLACEHOLDER_SECRET = "CHANGE_ME_IN_PRODUCTION"
PLACEHOLDER_DBPW = "CHANGE_ME_DB_PASSWORD"
INTERACTIVE = sys.stdin is not None and sys.stdin.isatty()


def step(msg):
    print(f"\n==> {msg}", flush=True)


def ok(msg):
    print(f"    OK  {msg}", flush=True)


def warn(msg):
    print(f"    !!  {msg}", flush=True)


def fail(msg, code=1):
    print(f"\nERROR: {msg}\n", file=sys.stderr, flush=True)
    sys.exit(code)


# ------------------------------------------------------------------------------------------------ 1. python + packages
def check_python():
    step("Python")
    v = sys.version_info
    if v < (3, 10):
        fail(f"Python 3.10 or newer is required (this is {v.major}.{v.minor}). Install Python 3.12 from python.org "
             "(Windows: tick 'Add python.exe to PATH') and run this again.")
    if v >= (3, 14):
        warn(f"Python {v.major}.{v.minor} is newer than the versions this server was tested with (3.12). If a package fails to "
             "install, install Python 3.12 next to it.")
    ok(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")


def missing_packages():
    missing = []
    for mod, pip_name in REQUIRED.items():
        try:
            importlib.import_module(mod)
        except Exception:  # ImportError, or psycopg without its compiled library
            missing.append(pip_name)
    return missing


def run_pip(args):
    p = subprocess.run([sys.executable, "-m", "pip", *args], capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def pip_install(req_file):
    base = ["install", "--disable-pip-version-check", "-r", req_file]
    code, out = run_pip(base)
    if code != 0 and "No module named pip" in out:
        print("    pip is missing - trying to install it (ensurepip)...")
        subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade"], capture_output=True)
        code, out = run_pip(base)
    if code != 0 and "externally-managed-environment" in out:
        print("    This Python is managed by the operating system; retrying with --break-system-packages "
              "(only this project's packages are added).")
        code, out = run_pip(base + ["--break-system-packages"])
    if code != 0 and ("Permission denied" in out or "not writeable" in out or "Access is denied" in out):
        print("    No permission to install system-wide; retrying for the current user only.")
        code, out = run_pip(base + ["--user"])
    return code, out


def ensure_packages(args):
    step("Python packages")
    miss = missing_packages()
    if not miss:
        ok("all required packages are installed")
        return
    if args.no_install:
        fail("Missing packages: " + ", ".join(miss) + "\nInstall them with:  python -m pip install -r requirements.txt")
    print("    missing: " + ", ".join(miss) + "\n    installing (needs internet, a few minutes the first time)...", flush=True)
    code, out = pip_install("requirements.txt")
    if code != 0:
        warn("the tested package versions could not be installed here; trying newer compatible versions (requirements-flex.txt)")
        code, out = pip_install("requirements-flex.txt")
    if code != 0:
        tail = "\n".join(out.strip().splitlines()[-12:])
        fail("Could not install the Python packages.\n" + tail +
             "\n\nCheck the internet connection. On Linux you may need:  sudo apt install python3-pip\n"
             "On Windows use Python 3.12 from python.org. Then run this again.")
    importlib.invalidate_caches()
    try:  # a --user install may not be on sys.path yet
        import site
        us = site.getusersitepackages()
        if us and us not in sys.path:
            sys.path.append(us)
    except Exception:
        pass
    still = missing_packages()
    if still:
        fail("These packages are still not importable after installing: " + ", ".join(still) + "\nTry:  python -m pip install -r requirements.txt")
    ok("packages installed")


# ------------------------------------------------------------------------------------------------ 2. .env
def ensure_env():
    step("Configuration (.env)")
    env = ROOT / ".env"
    example = ROOT / ".env.example"
    if not env.exists():
        text = example.read_text() if example.exists() else (
            "DATABASE_URL=postgresql+psycopg://tantra:CHANGE_ME_DB_PASSWORD@localhost:5432/factory_tantra\nSECRET_KEY=CHANGE_ME_IN_PRODUCTION\n")
        created = True
    else:
        text = env.read_text()
        created = False
    new = text
    if PLACEHOLDER_SECRET in new:
        new = new.replace(PLACEHOLDER_SECRET, secrets.token_urlsafe(48))
    if PLACEHOLDER_DBPW in new:
        new = new.replace(PLACEHOLDER_DBPW, secrets.token_hex(16))
    if created or new != text:
        env.write_text(new)
        try:
            os.chmod(env, 0o600)
        except OSError:
            pass
        ok(".env " + ("created" if created else "updated") + " with a new random secret key / database password")
    else:
        ok(".env found")
    from app.core.config import get_settings
    get_settings.cache_clear()
    return get_settings()


# ------------------------------------------------------------------------------------------------ 3. PostgreSQL
def pg_help_down(url):
    host, port = url.host or "localhost", url.port or 5432
    win = (
        "  Windows: install PostgreSQL 16 from https://www.postgresql.org/download/windows/ (remember the password you type for the\n"
        "  'postgres' user), then make sure the service 'postgresql-x64-16' is running (Win+R -> services.msc).\n")
    lin = (
        "  Linux:   sudo apt install postgresql postgresql-contrib   and   sudo systemctl enable --now postgresql\n")
    return (f"PostgreSQL is not answering at {host}:{port}.\n" + (win if os.name == "nt" else lin + win.replace("Windows:", "Windows (other PC):")) +
            f"  If PostgreSQL uses another port or host, correct DATABASE_URL in {ROOT / '.env'}.")


def pg_connect(url, dbname=None, user=None, password=None, timeout=6):
    import psycopg
    return psycopg.connect(host=url.host or "localhost", port=url.port or 5432, user=user or url.username,
                           password=password if password is not None else url.password, dbname=dbname or url.database,
                           connect_timeout=timeout, autocommit=True)


def classify(err: Exception) -> str:
    m = str(err).lower()
    if any(k in m for k in ("connection refused", "could not connect", "timeout", "timed out", "no route", "name or service",
                            "could not translate host", "actively refused", "server closed the connection")):
        return "down"
    if "does not exist" in m and "database" in m:
        return "nodb"
    if "authentication failed" in m or ("role" in m and "does not exist" in m):
        return "auth"
    return "other"


def admin_connection(url, args):
    """Connect as the PostgreSQL administrator. Returns an open connection or None."""
    import psycopg
    admin_url = args.admin_url or os.environ.get("TANTRA_ADMIN_URL")
    tries = []
    if admin_url:
        from sqlalchemy.engine import make_url
        a = make_url(admin_url)
        tries.append((a.username, a.password, a.database or "postgres", a.host, a.port))
    else:
        pw = os.environ.get("PGPASSWORD")
        tries.append(("postgres", pw, "postgres", url.host, url.port))
    for user, pw, db, host, port in tries:
        u = type("U", (), {"host": host or url.host, "port": port or url.port, "username": user, "password": pw, "database": db})
        try:
            return pg_connect(u, dbname=db, user=user, password=pw)
        except Exception:
            pass
    if not admin_url and INTERACTIVE:
        print("\n    The database or its user does not exist yet. Enter the PostgreSQL administrator password\n"
              "    (the one you chose for the 'postgres' user when PostgreSQL was installed) so they can be created.")
        for _ in range(3):
            pw = getpass.getpass("    postgres password (empty = give up): ")
            if not pw:
                break
            u = type("U", (), {"host": url.host, "port": url.port, "username": "postgres", "password": pw, "database": "postgres"})
            try:
                return pg_connect(u, dbname="postgres", user="postgres", password=pw)
            except Exception as e:
                warn("that did not work: " + str(e).strip().splitlines()[0][:100])
    return None


def manual_sql(url):
    return (f"  CREATE ROLE {url.username} LOGIN PASSWORD '<the password in DATABASE_URL>';\n"
            f"  CREATE DATABASE {url.database} OWNER {url.username};\n"
            "  (run them as the PostgreSQL administrator: Linux  sudo -u postgres psql   |   Windows  SQL Shell (psql) -> user postgres)\n"
            "  or start this program again in a terminal with --admin-url postgresql://postgres:PASSWORD@localhost:5432/postgres")


def ensure_database(settings, args):
    step("PostgreSQL database")
    from sqlalchemy.engine import make_url
    url = make_url(settings.database_url)
    if not url.drivername.startswith("postgresql"):
        fail("DATABASE_URL must be a PostgreSQL URL (postgresql+psycopg://user:password@host:5432/database).")
    try:
        pg_connect(url).close()
        ok(f"connected to {url.database} on {url.host or 'localhost'}:{url.port or 5432} as {url.username}")
        return url
    except Exception as e:
        kind = classify(e)
        detail = str(e).strip().splitlines()[0][:160] if str(e).strip() else repr(e)
        if kind == "down":
            fail(pg_help_down(url) + f"\n  (details: {detail})", 2)
        if kind == "other":
            fail(f"Could not use the database: {detail}", 2)
    print("    the database or its user is missing or the password in .env does not match - setting it up...")
    conn = admin_connection(url, args)
    if conn is None:
        fail("Cannot create the database automatically (no administrator access).\nCreate it by hand:\n" + manual_sql(url), 2)
    from psycopg import sql
    with conn:
        cur = conn.cursor()
        cur.execute("select 1 from pg_roles where rolname=%s", (url.username,))
        if cur.fetchone():
            cur.execute(sql.SQL("alter role {} login password {}").format(sql.Identifier(url.username), sql.Literal(url.password or "")))
            ok(f"user '{url.username}' exists - password synchronised with .env")
        else:
            cur.execute(sql.SQL("create role {} login password {}").format(sql.Identifier(url.username), sql.Literal(url.password or "")))
            ok(f"user '{url.username}' created")
        cur.execute("select 1 from pg_database where datname=%s", (url.database,))
        if cur.fetchone():
            ok(f"database '{url.database}' already exists")
        else:
            cur.execute(sql.SQL("create database {} owner {}").format(sql.Identifier(url.database), sql.Identifier(url.username)))
            ok(f"database '{url.database}' created")
    try:
        pg_connect(url).close()
    except Exception as e:
        fail("Created the database but still cannot connect with the .env credentials: " + str(e).strip()[:200], 2)
    ok("connection works")
    return url


# ------------------------------------------------------------------------------------------------ 4. migrations
def migration_state():
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine
    from app.core.config import get_settings
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    head = ScriptDirectory.from_config(cfg).get_current_head()
    eng = create_engine(get_settings().database_url)
    try:
        with eng.connect() as c:
            cur = MigrationContext.configure(c).get_current_revision()
    finally:
        eng.dispose()
    return cfg, cur, head


def ensure_migrations(args):
    step("Database migrations")
    cfg, cur, head = migration_state()
    if cur == head:
        ok(f"database is up to date (revision {head})")
        return
    from alembic import command
    if cur is None:
        print("    empty database: creating the tables...")
    else:
        print(f"    existing database at revision {cur}; upgrading to {head}. Existing data is kept (migrations only add / convert).")
        if not args.no_backup:
            p = subprocess.run([sys.executable, "-m", "scripts.backup"], capture_output=True, text=True)
            if p.returncode == 0:
                ok("backup made before the upgrade: " + (p.stdout.strip().splitlines() or ["storage/backups"])[-1])
            else:
                warn("no backup could be made (pg_dump not found?). Make one yourself if this data matters:  python -m scripts.backup")
    command.upgrade(cfg, "head")
    _, cur2, _ = migration_state()
    ok(f"database is now at revision {cur2}")


# ------------------------------------------------------------------------------------------------ 5. owner
def ensure_owner(args):
    step("Owner account")
    from scripts.create_owner import create_owner, owner_exists
    if owner_exists():
        ok("an owner account exists")
        return
    user = args.owner_user or os.environ.get("TANTRA_OWNER_USER")
    name = args.owner_name or os.environ.get("TANTRA_OWNER_NAME")
    pw = os.environ.get("TANTRA_OWNER_PASSWORD")
    if not (user and name and pw):
        if not INTERACTIVE:
            warn("there is no owner account yet and this is not an interactive terminal. Create one with:\n"
                 "        python -m scripts.create_owner --username owner --full-name \"Factory Owner\"\n"
                 "      (or set TANTRA_OWNER_USER / TANTRA_OWNER_NAME / TANTRA_OWNER_PASSWORD and start again)")
            return
        print("    There is no owner account yet. Create it now (you sign in to the app with it).")
        user = user or (input("    owner username [owner]: ").strip() or "owner")
        name = name or (input("    full name [Factory Owner]: ").strip() or "Factory Owner")
        while True:
            pw = getpass.getpass("    owner password (min 8 characters): ")
            if len(pw) < 8:
                warn("too short")
                continue
            if getpass.getpass("    repeat password: ") != pw:
                warn("the two passwords differ")
                continue
            break
    try:
        ok(create_owner(user, name, pw))
    except ValueError as e:
        fail(str(e))


# ------------------------------------------------------------------------------------------------ 6. run
def lan_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.append(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        for a in socket.gethostbyname_ex(socket.gethostname())[2]:
            if a not in ips and not a.startswith("127."):
                ips.append(a)
    except Exception:
        pass
    return ips


def port_free(host, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind((host if host != "0.0.0.0" else "", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(description="Factory Tantra server launcher (no virtual environment needed)")
    ap.add_argument("--host", default=os.environ.get("TANTRA_HOST", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("TANTRA_PORT", "8000")))
    ap.add_argument("--check", action="store_true", help="diagnose only: change nothing and do not start the server")
    ap.add_argument("--no-install", action="store_true", help="do not install missing Python packages")
    ap.add_argument("--no-backup", action="store_true", help="do not back up an existing database before upgrading it")
    ap.add_argument("--admin-url", help="PostgreSQL administrator URL used once to create the user and database")
    ap.add_argument("--owner-user")
    ap.add_argument("--owner-name")
    args = ap.parse_args()

    print("Factory Tantra server V2.2")
    check_python()
    ensure_packages(args)
    if args.check:
        # read-only diagnosis
        step("Configuration (.env)")
        from app.core.config import get_settings
        s = get_settings()
        if not (ROOT / ".env").exists() or PLACEHOLDER_SECRET in s.secret_key:
            warn(".env is missing or still has placeholder values - a normal start creates it")
        else:
            ok(".env found")
        step("PostgreSQL database")
        from sqlalchemy.engine import make_url
        url = make_url(s.database_url)
        try:
            pg_connect(url).close()
            ok("database reachable")
            cfg, cur, head = migration_state()
            (ok if cur == head else warn)(f"migration revision {cur} (latest {head})" + ("" if cur == head else " - a normal start upgrades it"))
            from scripts.create_owner import owner_exists
            (ok if owner_exists() else warn)("owner account " + ("exists" if owner_exists() else "missing - a normal start creates it"))
        except Exception as e:
            kind = classify(e)
            warn(pg_help_down(url) if kind == "down" else "cannot use the database: " + str(e).strip().splitlines()[0][:160])
            sys.exit(2)
        print(f"\nPort {args.port}: " + ("free" if port_free(args.host, args.port) else "IN USE (another program, or the server is already running)"))
        return
    settings = ensure_env()
    ensure_database(settings, args)
    ensure_migrations(args)
    ensure_owner(args)

    step("Starting the server")
    if not port_free(args.host, args.port):
        fail(f"Port {args.port} is already in use. The server may already be running (open http://localhost:{args.port}/health), "
             f"or choose another port:  python run_server.py --port 8001", 3)
    ips = lan_ips()
    print(f"\n    Server address for the phone app:   " + "   or   ".join(f"http://{ip}:{args.port}" for ip in ips or ["http://<this-computer-ip>:%d" % args.port]))
    print(f"    Check in a browser:                 http://localhost:{args.port}/health      API docs: http://localhost:{args.port}/docs")
    if os.name == "nt":
        print(f"    Phones cannot connect? Allow the port in Windows Firewall (run once as Administrator):\n"
              f"      netsh advfirewall firewall add rule name=\"Factory Tantra\" dir=in action=allow protocol=TCP localport={args.port}")
    print("    Stop with Ctrl+C. Keep this window open while people use the app (see the guides for running it as a service).\n", flush=True)
    import uvicorn
    uvicorn.run("app.main:app", host=args.host, port=args.port, proxy_headers=True, log_level="info")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
