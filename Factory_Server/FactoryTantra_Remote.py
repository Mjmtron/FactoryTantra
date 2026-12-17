"""Factory Tantra one-click remote launcher (Windows/Linux/macOS).

Starts the local FastAPI app and a Cloudflare Quick Tunnel. Quick Tunnels are
for evaluation/testing: the public URL changes each run and relies on the
Factory Tantra login for application access. For production use a named
Cloudflare Tunnel, Access policy review, and HTTPS/domain configuration.
"""
from __future__ import annotations
import os, shutil, signal, subprocess, sys, threading, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("TANTRA_PORT", "8000"))
BASE = f"http://127.0.0.1:{PORT}"


def find_cloudflared() -> str | None:
    local = ROOT / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
    return str(local) if local.exists() else shutil.which("cloudflared")


def wait_health(timeout: int = 75) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=3) as r:
                if r.status == 200:
                    print("[OK] API health check passed")
                    return True
        except Exception:
            time.sleep(2)
    return False


def pump_tunnel_output(proc: subprocess.Popen) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            print("[TUNNEL] " + line, flush=True)
            if "trycloudflare.com" in line:
                import re
                match = re.search(r"https://[a-zA-Z0-9.-]+\.trycloudflare\.com", line)
                if match:
                    print("\nREMOTE API URL: " + match.group(0), flush=True)
                    print("Set this URL as the server address in the Factory Tantra app.\n", flush=True)


def main() -> int:
    py = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    uvicorn = ROOT / ".venv" / ("Scripts/uvicorn.exe" if os.name == "nt" else "bin/uvicorn")
    if not py.exists() or not uvicorn.exists():
        print("ERROR: Python environment not found. First install the server using scripts/install.ps1.")
        return 2
    if not (ROOT / ".env").exists():
        print("ERROR: .env is missing. Complete the server installation first.")
        return 2
    tunnel_bin = find_cloudflared()
    if not tunnel_bin:
        print("ERROR: cloudflared not found. Install it from https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/ or place cloudflared.exe beside this file.")
        return 2

    os.chdir(ROOT)
    server = subprocess.Popen([str(uvicorn), "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=ROOT)
    tunnel = None
    try:
        print(f"Starting Factory Tantra API on {BASE} ...")
        if not wait_health():
            print("ERROR: API did not become healthy. Check PostgreSQL and server installation.")
            return 3
        print("[OK] Local API is online")
        print("Starting encrypted HTTPS Cloudflare Quick Tunnel ...")
        tunnel = subprocess.Popen([tunnel_bin, "tunnel", "--url", BASE], cwd=ROOT,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, bufsize=1)
        threading.Thread(target=pump_tunnel_output, args=(tunnel,), daemon=True).start()
        print("Keep this window open. Closing it stops the server and remote tunnel.")
        while server.poll() is None and tunnel.poll() is None:
            time.sleep(1)
        print("A process stopped. Shutting down the other process...")
        return 1
    except KeyboardInterrupt:
        print("\nStopping Factory Tantra...")
        return 0
    finally:
        for proc in (tunnel, server):
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()

if __name__ == "__main__":
    raise SystemExit(main())
