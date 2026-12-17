#!/usr/bin/env python3
"""Checks the HTTPS front door of Factory Tantra remote owner access (standard library only).

    python verify_remote.py https://factory.lan                 # LAN / VPN setup
    python verify_remote.py https://tantra.example.com --internet   # internet-facing: also proves everything else is closed
Options: --insecure (do not verify the certificate; only for a first test with a private CA you have not installed yet)
         --rate-limit-test (sends 15 wrong sign-ins for a fake user to prove throttling; they appear in the audit log)
         --probe-ports 5432,8000 (TCP ports that must NOT accept connections from where you run this)
Exit code 0 = every check passed."""
import argparse
import json
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("url")
ap.add_argument("--internet", action="store_true")
ap.add_argument("--insecure", action="store_true")
ap.add_argument("--rate-limit-test", action="store_true")
ap.add_argument("--probe-ports", default="")
a = ap.parse_args()
base = a.url.rstrip("/")
ctx = ssl.create_default_context()
if a.insecure:
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
fails = 0


def req(path, method="GET", data=None, headers=None):
    r = urllib.request.Request(base + path, method=method, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=10, context=ctx) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def check(name, ok, extra=""):
    global fails
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}{(' - ' + extra) if extra and not ok else ''}")
    fails += 0 if ok else 1


print(f"Checking {base}")
https = base.startswith("https://")
try:
    st, h, body = req("/owner-console/")
except Exception as e:                       # certificate / connection problems
    print(f"  [FAIL] cannot reach {base}/owner-console/: {e}")
    sys.exit(1)
check("owner console page loads", st == 200, f"HTTP {st}")
csp = h.get("content-security-policy", "")
check("Content-Security-Policy blocks inline/foreign scripts", "script-src 'self'" in csp and "frame-ancestors 'none'" in csp)
check("X-Frame-Options DENY", h.get("x-frame-options") == "DENY")
check("X-Content-Type-Options nosniff", h.get("x-content-type-options") == "nosniff")
check("console is not cached", h.get("cache-control") == "no-store")
if https:
    check("Strict-Transport-Security present", "max-age" in h.get("strict-transport-security", ""))
else:
    print("  [WARN] connection is plain http - acceptable only on the factory LAN or inside the VPN")
check("no 'Server' version banner leaked", "caddy" not in h.get("server", "").lower() and "uvicorn" not in h.get("server", "").lower())

st, h, body = req("/health")
check("health endpoint answers", st == 200)

st, h, body = req("/auth/web/login", "POST", json.dumps({"username": "verify-probe", "password": "not-a-real-password"}).encode(),
                  {"Content-Type": "application/json"})
check("wrong browser sign-in is refused cleanly (401/403/423, never 500)", st in (401, 403, 423), f"HTTP {st}")
if st in (401, 403, 423):
    check("no session cookie is set for a failed sign-in", "set-cookie" not in h)

st, h, body = req("/owner/overview")
check("analytics need a sign-in (401)", st == 401, f"HTTP {st}")
st, h, body = req("/storage/dashboard")
check("storage dashboard needs a sign-in (401)", st == 401, f"HTTP {st}")

if a.internet:
    for p in ("/auth/login", "/auth/refresh", "/docs", "/redoc", "/openapi.json", "/users", "/orders", "/employees"):
        st, _, _ = req(p)
        check(f"{p} is NOT reachable from the internet", st in (404, 403), f"HTTP {st}")

if a.rate_limit_test:
    codes = [req("/auth/web/login", "POST", json.dumps({"username": "verify-probe", "password": "x" * 12}).encode(),
                 {"Content-Type": "application/json"})[0] for _ in range(15)]
    check("sign-in attempts are throttled (HTTP 429 appears)", 429 in codes, f"codes {sorted(set(codes))}")

host = urllib.parse.urlparse(base).hostname
for port in [int(p) for p in a.probe_ports.split(",") if p.strip()]:
    s = socket.socket()
    s.settimeout(3)
    try:
        s.connect((host, port))
        check(f"TCP {port} is closed to this computer", False, "connection accepted")
    except OSError:
        check(f"TCP {port} is closed to this computer", True)
    finally:
        s.close()

print("\nALL CHECKS PASSED" if not fails else f"\n{fails} CHECK(S) FAILED")
sys.exit(1 if fails else 0)
