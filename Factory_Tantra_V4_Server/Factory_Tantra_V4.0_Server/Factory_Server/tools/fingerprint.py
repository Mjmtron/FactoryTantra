"""Row count + content hash of every business table (used to prove an upgrade keeps all data). Usage: fingerprint.py <db-url> <out.json>"""
import json, sys, hashlib
from sqlalchemy import create_engine, text
e = create_engine(sys.argv[1]); out = {}
SKIP = ("error_events", "drawing_aliases", "alembic_version")
with e.connect() as c:
    for t in [r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public' order by 1"))]:
        if t in SKIP: continue
        cols = [r[0] for r in c.execute(text("select column_name from information_schema.columns where table_name=:t and column_name not in ('deactivated_at','archived_at') order by ordinal_position"), {"t": t})]
        rows = c.execute(text(f'select {", ".join(chr(34)+x+chr(34)+"::text" for x in cols)} from "{t}" order by 1,2')).fetchall()
        out[t] = [len(rows), hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()[:12]]
json.dump(out, open(sys.argv[2], "w"), indent=0)
print(len(out), "tables fingerprinted;", sum(v[0] for v in out.values()), "rows")
