# Troubleshooting
| Problem | Check |
|---|---|
| Browser: certificate warning | the Caddy root certificate is not installed on this PC (INSTALL_WINDOWS section C); or you typed an address different from the one in the Caddyfile |
| `factory.lan` not found | hosts file / router DNS; VPN connected? |
| 403 Forbidden from the proxy | your address is not in the Caddyfile's allowed networks (add the VPN subnet) |
| Sign-in says "requires https" | use the https address, or set `WEB_REQUIRE_HTTPS=false` for a pure-LAN setup |
| Sign-in says "owner and administrators" | the account's role lacks `dashboard.owner` |
| Sign-in fails after a few tries | locked 15 minutes / rate limit; wait. See the Security page |
| Console loads but "Signed out" repeatedly | cookie blocked (private window, https mismatch) or session older than 12 h |
| Caddy does not start | `caddy validate --config Caddyfile`; ports 80/443 used by IIS/Skype?; `logs\` |
| Let's Encrypt fails (internet path) | DNS record wrong, router not forwarding 80/443, time wrong on the server |
| Mobile app stopped working after the proxy | the app still uses `http://<server-ip>:8000` on the LAN; the internet Caddyfile does not publish `/auth/login` on purpose |
Run `python tools\verify_remote.py https://<name>` - it names the failing check.
