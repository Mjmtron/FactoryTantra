# Tailscale Networking

Tailscale is the private network between the factory server, the owner's computer and employees' phones. No port forwarding, no public IP, no WireGuard setup by hand. **Status:** the application side (secure cookie behind a TLS-terminating proxy, Developer > Network reading the Tailscale client) was tested; the Tailscale installation steps below were **not executed in the V4.0 build environment** (no Tailscale client there) and are marked accordingly.

## What each side needs
| Device | Needs |
|---|---|
| Factory server | Tailscale installed and signed in, set to start with Windows; Factory Tantra running |
| Owner computer | Tailscale + Chrome/Edge. **No** Node.js, Python or PostgreSQL |
| Employee phone | Tailscale + the Factory Tantra app |

## Addresses
Local on the server: `http://localhost:8000/desktop/`. Remote: the server's **Tailscale name or IP** (`tailscale ip -4` on the server; MagicDNS name such as `factory-pc.<tailnet>.ts.net`) followed by `:8000/desktop/` for plain HTTP, or without a port when using Tailscale Serve (below). Do not copy example addresses; read the real ones from Developer > Network or the Tailscale app.

## Two locks
1. **Tailscale** decides whether a device can reach the server (your tailnet's device approval and ACLs).
2. **Factory Tantra login and role permissions** decide what a person may do. A connected device is never signed in automatically.

## Option A: plain Tailscale address (simplest)
The server listens on all interfaces (`--host 0.0.0.0`). Allow port 8000 in Windows Firewall for the **Private** profile and the Tailscale range only. Traffic is encrypted by Tailscale (WireGuard) between devices; the browser shows `http://` because the page is not served over TLS. Browser cookies are then not `Secure`.

## Option B: Tailscale Serve (HTTPS inside the tailnet) - recommended where available
Tailscale Serve publishes a local service **only to your tailnet** with an automatically provisioned certificate for the MagicDNS name (HTTPS certificates and MagicDNS must be enabled for the tailnet in the Tailscale admin console; not verified here). On the server:
```
tailscale serve --bg --https=443 http://127.0.0.1:8000
tailscale serve status
```
Open `https://<server-magicdns-name>/desktop/`. Undo with `tailscale serve reset`. `--bg` keeps it configured across restarts per Tailscale's documentation.
Application behaviour (tested with a simulated proxy header): Uvicorn runs with proxy headers, so a request arriving from 127.0.0.1 with `X-Forwarded-Proto: https` is treated as https and the session cookie gets the **Secure** flag (`HttpOnly; SameSite=Strict; Path=/auth/web; Secure`). Set `WEB_REQUIRE_HTTPS=true` to refuse browser sign-in over plain http (localhost excepted).
**Never use `tailscale funnel`**: it publishes to the public internet. Do not expose PostgreSQL (5432).

## Android
Install Tailscale, join the tailnet, set the app's server address to the Tailscale name/IP (with `:8000` for Option A, or `https://name` for Option B).

## Diagnosing
Developer > Network shows the Tailscale state **only when the Tailscale client on the server answers** (`tailscale status --json`); otherwise it says *unknown* and why. It lists the server's Tailscale IPs, MagicDNS name and tailnet peers (host, OS, online, last seen). The public `/status` page answers without login when diagnosing from a phone.

## If the owner cannot connect
Tailscale connected on both devices? Server computer on and awake? `http://<server>:8000/status` in the phone browser answers? See [Troubleshooting](../05_Maintenance/Troubleshooting.md).
