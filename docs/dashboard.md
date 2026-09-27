# Local creative studio

The interactive dashboard replaces the old static bottle-reference page. Both http://127.0.0.1:8767/ and the previous `/bois-dargent-source-review.html` URL open it. It binds to loopback only; it is not publicly hosted. No third-party scripts, fonts or trackers.

Start with the Python environment containing Pillow:

```sh
python3 scripts/dashboard.py serve --port 8767
```

On this machine: `/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3`. Keep the process running to use the page. A restart retains decisions in ignored `data/state/dashboard.sqlite3`. ffprobe is needed to validate final video dimensions and duration; absent/invalid metadata blocks final approval.

## User actions

- The compact Your taste tile and its expanded library display photography and playable motion recommendations with Like, Not for me, Undo and optional comments. Multiple likes are allowed. Feedback is shared across posting slots, separated by medium, and persists locally in SQLite. A like is taste evidence, never delivery or reuse approval.
- Navigate weeks and scheduled perfumes; inspect the official bottle and source screenshot.
- Pick or pass actual draft images/videos, undo a choice, and optionally comment on each draft. One current pick per deliverable role. No product/direction editing, setup questions, reference-entry or work-request forms.
- Choices and comments bind to the exact file hash, role, medium and product/source context. Changed bytes or source context invalidate current choices, while prior events remain in the history. Adding another candidate does not invalidate an unchanged pick. Picks are creative evidence, not final upload approval or blanket style rules.
- The agent derives subsequent briefs from project-local review history, with still and video learning kept separate. There is no approved visual style before the pilot reviews. Provider configuration is handled outside this review page.
- Approve finished set for Drive only once all required final files are present, reuse-cleared, correctly proportioned, with a story video strictly under five seconds and a destination. Optional fourth is included only if present as a final. Approval binds exact files, source/evidence revision and destination. Changes and new draft feedback clear approval. Live Drive checks remain required before upload; uploader is not implemented here.

Delivery approval queues the unchanged finished set for its daily release; it does not mean upload immediately. Choose one saved random time per posting-day batch in the default 09:00–11:00 Vietnam window at least seven full days before posting. Shift the window earlier if it would violate the earliest post minus 168 hours; use start of posting day if the exact time is unknown. Whole-week advance review is allowed; future days remain held. The release policy is saved in config/workflow.json; timed upload execution is not implemented.

Decisions stay project-local. The dashboard never writes the workbook. Stale tabs/evidence are rejected. Same-origin requests and session tokens protect writes; only registered assets/outputs media can be served. Never use the production database for fake user decisions or test approvals.

## Automation interface

```sh
python3 scripts/dashboard.py events --pending
python3 scripts/dashboard.py state
python3 scripts/dashboard.py work 2026-09-28-morning researching 'Reviewing campaign and photographer references.'
python3 scripts/dashboard.py ack 1 2
```

Read the pending events, then inspect current state, not just old payloads. Process event types `review_reference`, `comment_reference`, `review_draft`, `comment_draft`, `approve_delivery`, `revoke_approval`. The old form actions are rejected. Historical events are retained but must not override the current policy. Handle related events together; do not create repeated work for the same job. Persist any actual result, then acknowledge only the handled event IDs. Never use the HTTP user-action endpoint to manufacture approvals or impersonate answers. Write machine progress through the `work` CLI. Stop rather than claim success when provider setup/budget or delivery prerequisites fail. Keep feedback separated by medium in the project decision records; do not promote it automatically to approved style.

The existing daily 09:00 Vietnam heartbeat reads this outbox. It does not execute immediately on every button click; the website makes that cadence visible. A future dedicated worker can consume this interface without changing review semantics.

## Review manifests

`data/state/reviews/<job-id>.json` stores machine-prepared evidence. This file is ignored. Fields:
- `product_name`, `concentration`, `size`, `official_url`, `reference_path`, `screenshot_path`, `captured_on`, `identity_note`.
- `references`: `url`, `title`, `note`, `status` (for example `To inspect`; do not label search results as reviewed).
- `assets`: each has a unique stable `id` (path fallback for older records), `role` (`hero`, `notes`, `detail`, `extra`, `video`), `path`, `stage` (`draft` or `final`), `source_kind`, `reuse_cleared` plus source/provenance fields. Keep one current final per role. Register only actual files. Do not reclassify official source images as generated candidates.

Scent notes must be verified for the exact selected variant. Hero 3:4, supporting cards 1:1, story video 9:16 with duration `0 < seconds < 5` (target 4). A provider's five-second minimum may be trimmed in editing, but cost accounting uses the full generated clip. Do not claim trimming reduces billed duration.

## Recommendation catalog and taste memory

The agent prepares ignored `data/state/recommendations.json`: stable `id`, `medium` (images/videos), `title`, `creator`, `source_url`, HTTPS `media_url`, optional `poster_url`, `note`, and explicit `revision`. The whole record is fingerprinted. When the reference changes, increment its revision; old feedback remains in events but is not displayed as feedback on the replacement. External media can change at the same URL: record source inspection dates/revisions and do not claim immutable byte identity for remote previews.

`reference_feedback` in the project SQLite database stores current choices and comments, separately from draft decisions. `state` exposes the catalog with current feedback; events expose the specific reference, source, medium and fingerprint. Concurrent edits to the same recommendation are rejected even from different posting slots. Reference feedback neither invalidates nor grants finished-file approval.

Before each new brief, read this current feedback alongside the medium's project memory. Extract patterns only from actual choices/comments; retain uncertainty and distinguish explicit user reasons from inferred preferences. Add a small number of varied recommendations as needed, instead of repeated broad research or model calls per click. This guides future prompting; it is not model fine-tuning.

Previews load directly from a narrow allowlist of original hosts (currently company.paris, claudialegge.com and images.squarespace-cdn.com), with source links and a fallback message. Remote previews require network access. No source media is copied into Git.

## Scent & concept

Each job has read-only Scent profile and Visual direction tiles, with on-demand details covering disclosed scent notes and sources, separate ingredient/INCI status, unknowns, justified visual choices, plans for all deliverables and critique of existing drafts. The Bois d’Argent pilot is populated; other jobs show pending until their exact variant is researched. See docs/scent-assessments.md. No new user input or approval control is required.

## Compact overview

Quentin requested one organized screen on 27 September 2026. The main page has five tiles: current draft with original-bottle thumbnail and quick feedback, sourced scent keywords, proposed visual direction/palette, inspiration thumbnails with votes, and deliverable progress. Week and perfume dropdowns replace the sidebar; there are no content tabs. Latest draft opens first. Detailed sources, comparisons, explanations, comments and final delivery review open in a closable dialog. Existing feedback and approval semantics remain unchanged.

The main overview fits the normal desktop/in-app viewport without scrolling. On narrow phones or short windows, allow scrolling to keep content accessible instead of clipping it. Progress is the percentage of the four required roles having an actual final file, not approval, QA completeness, generation activity, scent intensity, or budget remaining. Unmeasured values stay explicit; never invent note percentages or spend figures.

Current role vocabulary: Context hero, Studio/detail, Scent notes, Story. Assessment revision 3 incorporates the distinct role plans; existing v6 was generated under revision 2 and remains an earlier draft. Updating the plan does not generate new files or transfer approvals.
