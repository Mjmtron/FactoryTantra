# Release Checklist

## Automated (record the counts in the Test Report)
- [ ] Backend suite green; V4.0 suites green.
- [ ] Desktop: `npm run build` (type-check), `npm test`, `e2e/e2e_desktop.py`.
- [ ] Reference docs regenerated (`tools/gen_reference.py`), role guides regenerated (`tools/build_guides_md.py`), help content tests green.
- [ ] Android: `flutter analyze`, `flutter test`, `flutter build apk` (on a machine with Flutter).
- [ ] Version identical everywhere: `app/core/version.py`, desktop `package.json`, schema head, docs.

## Manual on the factory computer (Windows 11)
- [ ] Fresh install following [Installation Guide (Windows)](../01_Getting_Started/Installation_Guide_Windows.md); service starts without anyone logged in.
- [ ] Reboot test: PostgreSQL, Tailscale, backend, `/desktop/`, drawing scanner come up; `health_check.ps1` passes.
- [ ] Kill the backend process: the service restarts it; PostgreSQL retry works.
- [ ] Upgrade test from V3.1 data: counts equal before/after; backup taken and verified; restore of that backup onto a spare PC.
- [ ] Remote owner computer on Tailscale opens `/desktop/` and signs in; a connected device without credentials sees nothing.
- [ ] Phone (Android + Tailscale): sign in, update a task, check it appears on desktop and vice versa.
- [ ] Developer sign-in on phone and desktop; backup trigger; restart (with `ALLOW_SERVICE_RESTART=true`).
- [ ] Drawing library: register root, scan, aliases, link, worker opens PDF without seeing a path.
- [ ] Sleep disabled while on AC; BIOS "restore on AC power loss" set.

## Package
Four ZIPs + COMPLETE ZIP with README; server ZIP contains the desktop build and no `.env`, no `storage`, no `node_modules`.
