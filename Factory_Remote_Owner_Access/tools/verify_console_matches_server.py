#!/usr/bin/env python3
r"""Confirms the console files in this package are byte-identical to the ones the server serves (app/web/owner).
    python verify_console_matches_server.py D:\FactoryTantra\Factory_Server"""
import hashlib, sys
from pathlib import Path
here = Path(__file__).resolve().parent.parent / "console"
server = Path(sys.argv[1]) / "app" / "web" / "owner" if len(sys.argv) > 1 else None
if not server or not server.is_dir():
    sys.exit("usage: verify_console_matches_server.py <path to Factory_Server>")
bad = 0
for f in ("index.html", "app.js", "lib.js", "style.css"):
    a = hashlib.sha256((here / f).read_bytes()).hexdigest()
    b = hashlib.sha256((server / f).read_bytes()).hexdigest() if (server / f).exists() else None
    print(("OK       " if a == b else "DIFFERENT ") + f)
    bad += a != b
sys.exit(1 if bad else 0)
