# 67. Drawing Vault - registering server folders (V3.1)

Admin screens / API (`drawings.manage`):
* `POST /drawings/folders` `{path, label, order_id}` - e.g. `D:\Factory\Orders\ABC Industries\FT-1025\Drawings\` or `\\Factory-PC\Production\Drawings\`
* `PATCH /drawings/folders/{id}` - change label, order, path (a moved/renamed folder is re-pointed and re-scanned: identical files keep their identity and drawing links), activate / deactivate
* `POST /drawings/folders/{id}/verify` - exists? readable? how many PDFs? answer within `DRAWING_CHECK_TIMEOUT_S` (5 s) or "unavailable" (dead share)
* `GET /drawings/folders/policy`, `GET /drawings/folders?order_id=`

Checks on registration: absolute path only; `..` and `~` refused; Windows paths refused on a Linux server with a clear message; the folder must exist, be a directory, be readable; duplicate (same folder in any spelling/case) -> 409;
folder inside or containing a registered folder -> 409 (would index twice); with **`DRAWING_ALLOWED_ROOTS=D:\Factory;\\Factory-PC\Production`** (`;`-separated) anything outside - including via symlink - is refused. Empty = any folder an administrator names (as before).

**Order availability:** `GET /drawings/orders/{id}/availability` -> per part `ok | unique_match_available | choose | no_drawing_found | missing_on_server | changed_pending_approval`, folder health and plain warnings.
Matching uses drawing number, file name, the order number in the path and existing links; drawings in the order's own folder win ties. **Several different matches -> `choose`: an administrator must pick; nothing is linked silently**
(`POST /drawings/orders/{id}/link-unique` links only certain exact matches). Workers get states and plain messages only - never server paths or candidate lists - and open drawings through the authenticated endpoints.
