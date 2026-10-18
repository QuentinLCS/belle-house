# Completed-week Drive retention

AGENTS r139: the session below needs the personal account's Codex Desktop Google Drive connector (Advanced Protection blocks other API clients), so run it from Codex Desktop. `reference_run begin` no longer requires it within 30 minutes: it accepts this week's completed session while no deletion is interrupted and a fresh mount scan finds no weekly folder the session has not deleted or excluded. When a new week falls due, run the session once in Codex Desktop, then continue from T3 Code.

Once each week, when a new week falls due, run from Codex Desktop before the next reference_run begin:

```sh
.venv/bin/python scripts/weekly_drive_retention.py session
```

Keep this stdin session alive throughout the connector operations. It owns desktop-delivery.lock; never bypass an active worker. Busy means retry after the worker releases normally. This is an orchestrator workflow preflight, not a new unattended credential service. The minute-by-minute desktop worker remains responsible for uploads and rejects all expired-week destinations.

The standing user authorization permanently deletes complete Monday–Sunday weekly folders once the following Monday starts in Asia/Ho_Chi_Minh. It covers canonical weeks under the exact personal Graphic Designs / Facebook Posts root, including older weeks found on the next run. It overrides retaining final Drive outputs only for these completed weekly folders. Keep current/future weeks, the workbook, reference folders, reusable libraries, month parents and noncanonical folders. Keep local receipts and source evidence; do not recreate, regenerate or upload retired weeks. No backup of deleted deliverables is required. This is the sole narrow exception to desktop-only connector mutation: exact authorized weekly-folder DELETE while the helper owns the same desktop lock. No other connector writes are authorized.

The session prints candidates and unresolved prior requests. For each candidate, obtain fresh google_drive_get_file_metadata for Graphic Designs, Facebook Posts, its month and week in that order, requesting id,name,mimeType,parents,trashed,ownedByMe,capabilities(canDelete). Use Personal link_6ab806675a8c8191be91b6baf6bfa899. Obtain google_drive_search with exactly item_type=folder, topn=100, and special_filter_query_str="'me' in owners and trashed = false and '<MONTH_ID>' in parents". Preserve the raw request/response; the connector can omit ownership/trash metadata, so this exact query supplies that evidence. Capped or paginated ownership results remain held.

Send JSON lines to the live session:

- `{ "action": "authorize", "id": "WEEK_ID", "metadata": [ROOT_RESPONSE, POSTS_RESPONSE, MONTH_RESPONSE, WEEK_RESPONSE], "eligibility": {"request": EXACT_SEARCH_ARGUMENTS, "response": RAW_SEARCH_RESPONSE} }`
- Only on `status: authorized`, call the emitted google_drive_delete_file arguments exactly. This permanently deletes the folder and user-owned descendants. Retain the raw response.
- Re-list its month through google_drive_list_folder with top_k=1000 (increase if capped), then send `{ "action": "record", "id": "WEEK_ID", "delete_response": RAW_DELETE_RESPONSE, "parent_id": "MONTH_ID", "top_k": 1000, "parent_listing": RAW_LIST_RESPONSE }`. Do not claim quota reclaimed from parent absence alone; Google updates usage asynchronously.
- If the complete owner/active search excludes the candidate, send `{ "action": "exclude", "id": "WEEK_ID", "eligibility": {"request": EXACT_SEARCH_ARGUMENTS, "response": RAW_SEARCH_RESPONSE} }`. Report this exclusion; never delete someone else's week or treat absent ownership evidence as approval.
- Finally send `{ "action": "finish" }`; retain its receipt. Even a no-candidate session needs finish. reference_run begin requires this week's completed receipt still covering every due weekly folder (r139), so cleanup cannot silently be skipped at workflow start.

Interrupted delete_planned records are returned on the next session and block resending DELETE. Reconcile using exact-ID metadata. An explicit 404 plus complete parent absence marks `absent_after_interruption`, which does not assert who deleted it. When live metadata instead confirms the same recorded id, name, folder MIME type, explicit `trashed: false`, same parent and confirmed ownership, the interrupted hold clears and the candidate re-enters the normal authorization queue for fresh mount, ancestry and ownership rechecking; no automatic DELETE retry. Ownership is confirmed by `ownedByMe: true` or the existing exact owner/active/parent search eligibility protocol. Inadequate, inaccessible or ambiguous metadata keeps the record held. Send action=reconcile with id, receipt (the returned prior receipt path), metadata_file_id, metadata_response, parent_id, top_k, parent_listing; still-present reconciliations may include eligibility evidence (request and response). If tools are unavailable, report cleanup pending without inventing remote success.

Official semantics: https://developers.google.com/workspace/drive/api/guides/delete . Trash still consumes quota, so the user selected permanent deletion. Never empty account-wide Trash.
