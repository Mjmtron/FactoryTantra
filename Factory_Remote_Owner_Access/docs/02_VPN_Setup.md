# VPN (WireGuard)

A VPN puts the owner's PC *inside* the factory network, so nothing but the VPN port faces the internet. Preferred: WireGuard on the **router/firewall** (many support it). Otherwise on the factory server.
1. Install WireGuard (wireguard.com) on the owner's PC and on the server/router.
2. On each side generate a key pair (`wg genkey | tee private.key | wg pubkey > public.key`). **Never share or e-mail private keys.**
3. Fill `config\wireguard\server.conf.example` and `client.conf.example` (replace every `<...>`); VPN subnet `10.8.0.0/24`, factory LAN e.g. `192.168.1.0/24`.
4. Router: forward **UDP 51820** to the WireGuard host. Give the factory a DNS name (or a static IP) for `Endpoint`.
5. Server firewall: `04_Create_Firewall_Rules.ps1 -VpnSubnet 10.8.0.0/24` lets the VPN subnet reach 443 and 8000.
6. Test: connect the VPN on the owner PC, `ping 10.8.0.1`, open `https://factory.lan/owner-console/`.
Split tunnelling (only factory addresses through the tunnel) is configured by `AllowedIPs`. Alternatives such as Tailscale also work; the same rules apply (only the factory server is shared, no public ports). The VPN setup could not be tested here.
