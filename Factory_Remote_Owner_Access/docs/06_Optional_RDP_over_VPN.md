# Optional: Remote Desktop - VPN only
Not needed for Factory Tantra (the browser console replaces it). If you still want it for administration:
1. Never forward 3389 on the router. `04_Create_Firewall_Rules.ps1` creates a **block** rule for 3389.
2. Windows Firewall: a **block rule always wins over an allow rule**. So to permit RDP from the VPN you must first delete the `Tantra BLOCK 3389` rule
   (Windows then denies inbound 3389 by default) and only then add an allow rule for TCP 3389 with `RemoteAddress` = the VPN subnet only.
3. Require Network Level Authentication, a strong password for a non-default account, and an account-lockout policy.
This option was not tested.
