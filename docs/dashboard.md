# Local creative studio

The interactive dashboard replaces the old static bottle-reference page. Both http://127.0.0.1:8767/ and the previous `/bois-dargent-source-review.html` URL open it. It binds to loopback only; it is not publicly hosted. No third-party scripts, fonts or trackers.

Start with the Python environment containing Pillow:

```sh
python3 scripts/dashboard.py serve --port 8767
```

On this machine: `/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3`. Keep the process running to use the page. A restart retains decisions in ignored `data/state/dashboard.sqlite3`. ffprobe is needed to validate final video dimensions and duration; absent/invalid metadata blocks final approval.

## User actions

- Select a week and perfume posting slot from the schedule.
- Save the selected perfume, visual direction and free-text instructions; this records direction approval, not final delivery approval. Save edits before clicking Prepare this set.
- Prepare this set queues a work request for the scheduled preflight. The UI does not directly call a generation provider or spend credits. Paid generation remains disabled.
- Save source links, answer per-job questions, and enter separate image/video feedback.
- Inspect the official bottle/source screenshot and candidates. Approve finished set for Drive becomes available only when the three required images and required 9:16 video under five seconds are final, reuse-cleared and have a destination. The optional fourth is required only if a final fourth is actually included. Image ratios are checked from file metadata; video duration/dimensions are inspected with ffprobe. Readiness is not an aesthetic/identity approval.
- Approval snapshots hashes, evidence/brief/creative revision and destination; any change invalidates it. Feedback/answers also clear approval. Upload still needs a fresh live Drive route check and the uploader is not implemented here.

All answers remain project-local. The dashboard never writes the source workbook. Optimistic version checks reject stale tabs and changed evidence. Writes require a same-origin request and a session token; asset serving is restricted to registered review media under assets/outputs.

## Automation interface

```sh
python3 scripts/dashboard.py events --pending
python3 scripts/dashboard.py state
python3 scripts/dashboard.py work 2026-09-28-morning researching 'Reviewing Pinterest candidates.'
python3 scripts/dashboard.py ack 1 2
```

Read the pending events, then inspect current state, not just old payloads. Process event types `save_brief`, `feedback`, `answer`, `reference`, `request_work`, `approve_delivery`, `revoke_approval`. Handle related events together; do not create repeated work for the same job. Persist any actual result, then acknowledge only the handled event IDs. Never use the HTTP user-action endpoint to manufacture approvals or impersonate answers. Write machine progress through the `work` CLI. Stop rather than claim success when provider setup/budget or delivery prerequisites fail. Keep feedback separated by medium in the project decision records; do not promote it automatically to approved style.

The existing daily 09:00 Vietnam heartbeat reads this outbox. It does not execute immediately on every button click; the website makes that cadence visible. A future dedicated worker can consume this interface without changing review semantics.

## Review manifests

`data/state/reviews/<job-id>.json` stores machine-prepared evidence. This file is ignored. Fields:
- `product_name`, `concentration`, `size`, `official_url`, `reference_path`, `screenshot_path`, `captured_on`, `identity_note`.
- `references`: `url`, `title`, `note`, `status` (for example `To inspect`; do not label search results as reviewed).
- `questions`: stable `id` and human-readable `title`. Use only relevant questions; no passwords/API keys in forms.
- `assets`: each has `role` (`hero`, `notes`, `detail`, `extra`, `video`), `path`, `stage` (`draft` or `final`), `source_kind`, `reuse_cleared` plus source/provenance fields. Keep one current final per role. Register only actual files. Do not reclassify official source images as generated candidates.

Scent notes must be verified for the exact selected variant. Hero 3:4, supporting cards 1:1, story video 9:16 with duration `0 < seconds < 5` (target 4). A provider's five-second minimum may be trimmed in editing, but cost accounting uses the full generated clip. Do not claim trimming reduces billed duration.
