# Remote Access Guide

> **V3.0:** the owner can also use a desktop browser (`/owner-console/`). HTTPS proxy, firewall rules and VPN steps for it are in guide 52 and in the
> Remote Owner Access ZIP. Do not expose PostgreSQL or Remote Desktop to the internet.

Goal: the owner can watch the factory from home or on the road, **without** exposing PostgreSQL and **without** assuming a
public IP address. Read section 1 first - it decides which options apply to you.

## 1. Find out what kind of internet connection you have

1. On the factory computer open a web search for "what is my IP" and note the address.
2. Log into the **router** (usually `192.168.1.1`) and look at the WAN/Internet address.
3. Compare them:
   - **Same** -> you have a public IPv4 address. (It may still change - ask the ISP about a **static IP**.) Use section 3.
   - **Different**, and the router's WAN address starts with `100.64.`-`100.127.`, `10.`, `172.16-31.` or `192.168.` ->
     you are behind **CGNAT**: the outside world cannot reach you directly. Use section 4.
   - Your ISP gives **IPv6** (the router shows a global `2xxx:` address) -> section 4, option B may work for free.

Nothing below is needed if you only use the app **inside the factory Wi-Fi** - that works with no setup beyond a fixed LAN IP.

## 2. Local network (always do this)

- Reserve a fixed IP for the server PC (router: *DHCP reservation*, or static IP in the OS), e.g. `192.168.1.50`.
- Allow TCP port 8000 inbound on the PC firewall for the **private** network only.
- Phones: `http://192.168.1.50:8000`.

## 3. Public IP available: WireGuard VPN (recommended)

A VPN gives the phones a private address (`10.8.0.x`) that reaches the server. The app and WebSocket then run over an
encrypted tunnel, and only the single WireGuard UDP port is exposed - never PostgreSQL, never the API port.

**Server (Linux example, factory PC):**
```bash
sudo apt install wireguard
wg genkey | tee server.key | wg pubkey > server.pub
# /etc/wireguard/wg0.conf
[Interface]
Address = 10.8.0.1/24
ListenPort = 51820
PrivateKey = <contents of server.key>

[Peer]                      # one block per phone
PublicKey = <phone public key>
AllowedIPs = 10.8.0.2/32
```
`sudo systemctl enable --now wg-quick@wg0`. On Windows use the official WireGuard app and the same settings.

**Phone (WireGuard app from the Play Store):** create a tunnel with `Address = 10.8.0.2/32`, the server's public key,
`Endpoint = <public-ip-or-ddns-name>:51820`, `AllowedIPs = 10.8.0.1/32` (only the server, so other traffic stays normal),
`PersistentKeepalive = 25`. In Factory Tantra use `http://10.8.0.1:8000`.

**Router:** forward **UDP 51820** to the server PC's LAN IP. If your public IP changes, use a free dynamic-DNS name
(your router may have one built in) as the `Endpoint`.

## 4. CGNAT or no public IP: choices (honest trade-offs)

| Option | Cost | Notes |
|---|---|---|
| A. Ask the ISP for a public/static IP | Often small or free | Simplest. Then use section 3. |
| B. IPv6 | Free | If both the factory and the phone have IPv6, WireGuard can use the factory's IPv6 address as `Endpoint`. Open the UDP port in the router's IPv6 firewall. |
| C. A small rented server (VPS) as a relay | Small monthly fee | Run WireGuard on the VPS; the factory PC and the phones both connect *out* to it. Works behind any NAT. This is a recurring cost, so it is optional. |
| D. A managed mesh VPN such as Tailscale | Free tier exists | Easiest to set up but depends on a third party's coordination service - contrary to the "no third-party dependency" goal, so it is a convenience choice, not a requirement. |
| E. LAN only | Free | The app still works for everyone in the factory; remote viewing is simply unavailable. |

The server itself never needs to know which option you chose; it listens on port 8000.

## 5. HTTPS

Over a WireGuard tunnel traffic is already encrypted. If you also want HTTPS (required if you ever expose the API
without a VPN, which we **do not** recommend):

- **Caddy reverse proxy** (easiest): install Caddy, then `Caddyfile`:
  ```
  factory.example.com {
      reverse_proxy 127.0.0.1:8000
  }
  ```
  With a real domain name pointing at your public IP, Caddy obtains and renews a free Let's Encrypt certificate itself
  (needs ports 80/443 reachable).
- **Private network, no domain:** use `tls internal` in Caddy (it creates its own certificate authority); install Caddy's root
  certificate on each phone (*Settings -> Security -> Install certificate -> CA certificate*) and point the app at
  `https://10.8.0.1`.
- **Plain uvicorn:** `uvicorn app.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem`.

After switching the app to `https://`, remove `android:usesCleartextTraffic="true"` from
`android/app/src/main/AndroidManifest.xml` and rebuild.

WebSocket follows the page scheme automatically (`https://` -> `wss://`).

## 6. Security checklist for remote access

- Expose only the WireGuard UDP port (or 443 via Caddy). **Never** 5432 (PostgreSQL) and avoid exposing 8000 directly.
- Keep `.env` private; keep the PC and PostgreSQL updated.
- Give each phone its own WireGuard key; remove a lost phone's `[Peer]` block and **deactivate that employee's account** in the
  app (all their sessions end immediately).
- The server rate-limits logins (10/minute per address) and locks an account for 15 minutes after 5 wrong passwords.
