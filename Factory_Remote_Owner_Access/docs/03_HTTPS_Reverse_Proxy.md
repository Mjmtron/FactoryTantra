# HTTPS reverse proxy (Caddy)

* `Caddyfile.lan.example`: Caddy acts as its own certificate authority (`tls internal`), restricts source networks, adds HSTS, forwards to `127.0.0.1:8000` and tells the server the original scheme and client address (`X-Forwarded-*`). The server trusts these headers only from `127.0.0.1`, so keep Caddy on the same computer.
* `Caddyfile.internet.example`: public name + automatic Let's Encrypt certificate; **only** console routes are forwarded; all else answers 404. Router must forward TCP 80 and 443 to the server (80 is needed for certificate issue / renewal).
* **Trusting the certificate (LAN path):** install `data\pki\authorities\local\root.crt` into *Trusted Root Certification Authorities* on the owner PC. Browsers then show a normal padlock. Do not install it on devices you do not own.
* **Logs:** `C:\FactoryTantra\caddy\logs\access.log` (10 MB x 5). **Change the Caddyfile:** edit, `caddy validate`, restart the task (`Stop-ScheduledTask` / `Start-ScheduledTask FactoryTantraCaddy`).
* **IIS / nginx instead?** Any proxy works if it terminates TLS, sets `X-Forwarded-Proto` and `X-Forwarded-For`, and forwards the same routes. Only Caddy was tested.
