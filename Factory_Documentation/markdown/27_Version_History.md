# Version History

## 3.0.0 (this release)
Migrations 0011-0014 (additive). New: Drawing Vault (PDF indexing, change detection, links, worker access, server-rendered viewer, clear missing-file messages); per-step requirement (required / not required / skipped with reason) and handover view; role workspaces with multi-role switcher; Storage Guardian (safe clean-up, dashboard, verified / mirrored backups, restore test, DB health, archiving, upgrade rehearsal); desktop Owner Console with analytics, CSV export and owner-only finance; browser cookie sessions, failed-login audit, security headers; Remote Owner Access package (Caddy, firewall, VPN). Audit rows are no longer pruned by default. Server 299 tests; Flutter UI not compiled. See guides 42-60.

## 2.3.0 (this release)
Adaptive Workforce Intelligence. Migrations 0009-0010 (additive). New: append-only XP ledger (Earned / Pending / Bonus), adaptive XP engine with configurable weights (V2.2 formula stays the default),
corrections with reversal logs and XP difference, record-only anomaly flags, skill profiles / assessments / training, skill-gated assignment with recorded manager overrides, shared-task XP split,
productivity vs standard time (downtime excluded), performance record, 8 achievements, separate leaderboards, intelligence dashboard, 8 new app screens. See guides 34-41.

## 2.2.0
Migration 0008 (additive). Fixes: Mark-all-read / refresh error, layout overflow on Home and profile, auto-assignment ignoring default tasks. New: delete / edit / unsend messages;
remove orders, departments, machines, stock; no XP for the owner, XP for administrator work; "Working" clears itself; weekly database clean-up. Server 187 tests; app core harnesses 41 + 47 live checks.
The Flutter screens were edited without a Flutter SDK in the build environment (parser-checked only) - see `26_Testing_Report`.

## 2.1.0
Migrations 0004-0007. Highlights: three roles; employee preferences, availability, claiming; new assignment engine; sheet inventory (material / grade / thickness / size);
department issue / return / adjustments; material specifications and sheet sizes; Excel preview / approval / revisions; permanent component identity; bulk editor; process templates;
order tree and dashboard; QR; drawing viewer; rework list; System Health; new reports; form-state preservation; machine-required rule; Sync screen with the four states;
admins manage departments. Server 163 tests, app core 41 + 47 live checks.

## 1.x (previous)
Orders -> suborders -> components with per-component workflow; production tracking (single and bulk), remake / subtract rejection modes, overproduction guard;
inventory with reservations and immutable ledger; machines and downtime; notifications (WebSocket); owner dashboard; XP, levels, streaks, achievements, leaderboards; reports (JSON / Excel / PDF);
Excel import of new orders; attachments; deadline scan; backup / restore scripts; Linux installer; job titles, bonus XP, simple auto-assign, Excel bulk update, worker profile page,
account reset scripts. Migrations 0001-0003. 93 server tests, 41 live core checks.
