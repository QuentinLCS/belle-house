# Verification — 27 September 2026

- Connector read verified Office/XLSM MIME type and source modifiedTime. Download succeeded via authenticated file reference.
- Source content inspection restricted to Posting Schedule; 93 populated rows, 21 selected for 28 September–4 October.
- Source SHA-256 before and after local import matched.
- Repeat import produced no added/changed/removed entries.
- Four safety tests passed: source immutability and missing route; duplicate slot rejection; changed header rejection; brief change/removal detection.
- Drive root, week and all eight day folders inspected. Two PNGs downloaded and visually inspected; actual dimensions recorded.
- Facebook feed and highlighted story video inspected in browser. One playback rendition was 360×640 and 8.04 seconds, not evidence of original master quality.
- No source workbook writes, Drive mutations, Facebook posts, paid generation calls, subscription purchases or remote GitHub creation were performed.
- Full generation, approval ledger, compositing/export and Drive uploader integrations are not implemented or tested yet.

## Follow-up verification

- Meta Feed and Story sizes verified in official Ads Guide: 1440×1800 and 1440×2560 respectively. Legacy samples no longer govern exports.
- Seven tests passed, including month/year crossing folder plans. Source import remains unchanged.
- Connector profile returned the business account, not the requested personal account. Comment write failed with appNotAuthorizedToFile.
- One Givenchy D27 comment was visibly posted as Quentin in Safari before browser fallback was disallowed. No other comments were posted. Connector visibility/editing of that XLSM comment remains unverified.

## Follow-up: weekly planning and personal connector

27 September 2026, after the Codex restart:
- Explicit personal connection selection returns quentin.lechasles@gmail.com. Folder create/rename and metadata readback succeeded.
- Created and verified year/month/week/day routes for 28 September–4 October and 5–11 October. Month names are `09 - September 2026` and `10 - October 2026`; full dates remain on all week/day names. Legacy folders untouched, no media uploaded. Actual IDs are local ignored state.
- Personal file-comments API still returns no threads despite known D27. The refreshed XLSM's Posting Schedule relationships do not expose a comments part either. No comment POST was attempted. The connector has no comment DELETE operation, so the authorized disposable test could not be completed safely.
- Reusable manual API diagnostic added; it is no-op by default, needs independent OAuth setup and fresh interactive permission. Tested with a fake API only, not live credentials.
- Daily heartbeat updated to 09:00 Vietnam time only. Weekly batching, cached natural wording, retained active batches and the explicit first-week timing exception are recorded. The exception expires 4 October and changes no spending or upload gates.
- 21 unit tests passed: source immutability/schema/delta, month/year boundaries, seven-day rule, bounded exception expiry, duplicate/identity/visibility guards, and single-test cleanup/no retry behavior. Local importer ran against the fresh snapshot without modifying it.
- Code and policy are implemented; generation, spend accounting, review ledger and media uploader remain pending. Neither a draft comment nor a prepared folder constitutes completed image/video production.

### Subsequent retained-comment test

Quentin waived deletion and authorized one retained test. The personal connector created exactly `test` and a separate comments-list call returned the same ID/content with author Quentin and `me: true`. No additional question/reply was sent and no workbook content was changed. The earlier write blocker is resolved for this connector operation. Reply roundtrip is still pending; D27 remains absent from the listing. Exact provider receipt is in ignored local state. No repeat test is authorized.

### User-visible test failed

Quentin could not see the retained test in the document. API re-read confirms the record still exists, is not deleted, and has anchor null: D26 is only quoted context. Treat API storage success and human-visible commenting as separate checks. Automatic questions remain blocked pending usable visibility and human reply verification. Drive preview is an unverified diagnostic route; no further comment writes were made.
