# Offline Operation and Connectivity

## Four connection states (app header / Sync screen)
**Connected**, **Reconnecting**, **Device offline** (the phone has no network), **Factory server unavailable** (the phone has Wi-Fi/internet
but the factory server does not answer). Internet access is never confused with server access. The Sync screen (More -> Sync) shows the
state with an explanation, the last successful connection to the factory server, how many entries are waiting, how many failed, and a
**SYNC NOW** button that retries everything waiting.

## What works offline
Only **production entries** - start, progress, issue - are saved on the phone with a unique operation id and sent later through
`POST /sync/batch`. The server answers each entry `applied`, `duplicate` (already received - never counted twice) or `rejected`
(with the reason, e.g. quantity above what is pending). Rejected entries are kept under **Failed** with the server's reason and are never
retried forever; check the task, enter the work again if needed, then dismiss the entry.

## What needs a live connection (by design)
Inventory (stock entry, issue, return, adjustment), claiming tasks, orders, Excel preview / approval, bulk edit, employee and settings
changes: stock and conflicts are validated on the server, so these are **not** queued silently. The app says so when the server cannot be reached
and keeps your entries.

## Forms keep your entries
- A missing or invalid field is highlighted with a clear message; **every other value is preserved** and you correct and resubmit.
- Mandatory fields are marked `*`, optional ones are not. All problems are shown at once.
- Entries are saved as a draft while you type (also across app restarts) and cleared only after the server accepted them.
- Double taps send once. Server refusals (409 / 422) show the server's message on the right field.
- Progress form: if the owner switches on **Require the machine on production entries** (System health screen), stages that use a machine
  must name it; the server enforces it too (default off).

## After a server restart
The app reconnects by itself, replays the queue and shows "Reconnecting" in between. Tested at the core level (live harness); not tested on real phones.


## V2.3
Offline behaviour is unchanged. Production updates still carry a `client_op_id`; a replay (retry after a lost connection or a server restart) returns the original result and now also awards XP **once** (ledger key `log:<id>:award`, tested). Correction requests, XP screens, skills, performance and the dashboard need the server (they are read/online actions; they show the normal error when offline).
