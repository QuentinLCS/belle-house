## Completed output archives — 5 October 2026

Delivered job outputs, including masters and intermediates, move to verified immutable private Drive archives and are removed locally. Delivered local masters and intermediates are discarded; new work needs an explicit production request and working sources. See [archive, verification and restore commands](output-archives.md). This supersedes older requirements to retain delivered bytes locally; QA and receipt history remains.

## Automatic uploads without AI — latest 28 September 2026

Quentin explicitly requested automatic upload of all current finished deliverables, including every format and revised bytes. `scripts/desktop_delivery.py` now owns release through the personal Google Drive desktop mount; no AI, browser or connector write is needed per upload. The local LaunchAgent checks every minute, independent of the review website. Read docs/desktop-delivery.md and the current worker status for actual installation/run evidence. Do not confuse configured code with a completed cloud upload.

Only accepted, QA-passed current exports are released; internal files, sources, credentials and rejected attempts remain local. Preserve the seven-day daily release policy and explicit current Monday onboarding exception. Check the source schedule read-only, all folder IDs and exact hashes. Replace existing bytes without changing their file identity; retain local reservations/backups and stop on uncertain changes. Local `handed_to_drive` and remote `cloud_verified` are separate. Google Drive must be running and syncing; the Mac must be awake. New perfume routes require a bound verified folder chain before release. Do not use the old connector write path alongside this worker. This supersedes statements that every upload requires an active Codex run or that no deterministic release worker exists. Generation automation remains separate.

## Automatic acceptance after QA — latest 28 September 2026

Quentin explicitly instructed: “no need to approve, as i said earlier i want an auto approval from now on”. Manual Pick and delivery approval are no longer required. The configured `auto_accept_after_qa` mode records policy acceptance immediately after a complete nominated current set passes exact-file QA, source checks, valid-format and destination checks, without inventing human votes. A current rejection/comment or pending feedback holds acceptance; changed hashes/context invalidate it. The earlier 24-hour window and pilot-manual-only requirements are superseded for this mode.

Acceptance readiness is separate from worker availability. The local evaluator may accept and queue files during an active run while `worker_ready` remains false. `dashboard.py automation-tick` persists this decision and its exact scope; the website exposes the status and an off switch. It does not make an always-on generation/uploader service exist. Revalidate policy, QA, hashes, feedback and destination at actual release. Budget limits, no paid retries, seven-day delivery timing and explicit onboarding exceptions remain. Do not upload merely because acceptance occurred. Manual approval remains available when automatic acceptance is off.

## Apply feedback to future production — 28 September 2026

Every new chat correction or website comment must be incorporated before the next relevant generation. Follow docs/feedback-loop.md and read memory/feedback-rules.json. Determine whether the feedback is shared, image-only, video-only, perfume-specific or draft-specific; do not turn every rejection into a universal rule. Update affected active briefs, reusable prompts and project memory, resolve superseded preferences, and bind the final prompt to the current feedback revision in the generation plan. Executed prompts stay historical. Comments are not approvals or spending authorization; acknowledge website events only when their requested work is handled. This is a required production step, not a claim that an unattended worker is running.

## Delivered revision updates — latest 27 September 2026

Use `scripts/drive_delivery.py next` for both new files and revisions. It matches posting job + role + export profile to verified receipts and updates existing Drive file bytes in place, preserving the file ID/link; never create duplicates for revised exports. Handle its `needs_metadata` response with a fresh personal-connector metadata read before continuing. Dispatch the returned create/update tool; record submission and verify readback. Old receipts become superseded only after verified replacement. Unknown or uncertain remote state stops instead of retrying. Current exact-file approval is still required; this is not an enabled unattended uploader. See docs/drive-delivery.md.

## Full format families are delivered — latest 27 September 2026

Quentin explicitly requested every format of each approved creative version. Selecting a role identifies its current format family; delivery approval binds every existing export in that family, with exact file hashes. The delivery panel lists each format and counts exported files separately from the five creative-role picks. Do not include historical attempts, silently omit missing/rejected formats, or duplicate uploads already verified. All four pilot images have five formats; the portrait video has four safe crops, with no landscape export. The earlier primary-files-only delivery behavior is superseded.

## Drive delivery integration — latest 27 September 2026

Original padded full-year folder names are restored. Website approval now atomically queues exact selected files. `scripts/drive_delivery.py` provides a durable personal-connector upload protocol: fresh identity/ancestry checks, immutable byte snapshots, pre-POST reservations, no uncertain retries, per-file metadata receipts and dashboard status. The attended Bois d’Argent pilot has five verified uploads. The website is not a standalone background uploader; general scheduled release and autonomous production remain disabled. See docs/drive-delivery.md. This supersedes earlier statements that no upload adapter or queue exists, not the approval/timing/budget constraints.

## Celebrity usage checks are advisory — latest user override, 27 September 2026

Quentin explicitly removed celebrity usage-evidence and portrait-permission blocking from the script. Under `celebrity_policy.usage_evidence_gate: advisory`, these facts remain visible but do not block picking or delivery approval, and do not create a celebrity source-use delivery hold. Do not change unknown permission to cleared or invent verified claims. Preserve exact-file/context checks, valid formats, selected required roles and actual destination approval. Other media policies are unchanged. This overrides earlier celebrity evidence/portrait gate requirements in this file.

## Verified celebrity matches count toward completion — latest 27 September 2026

A current verified celebrity-use match immediately adds the celebrity image to required roles and the progress denominator, even before portrait rights are cleared or the image is generated. Four ordinary picks with a verified match are 4/5 = 80%, not 100%. Keep the fifth item visible with Needs portrait / To create / To review / Selected states. Portrait clearance gates production; it never silently removes required work. Completion and whole-set approval require a picked current celebrity file. An unverified lead or negative search is not a verified match. The required fourth photograph is separate from the celebrity role; r70 includes already produced jobs from 3 October 2026 onward and leaves earlier jobs unchanged. Existing picks stay intact; no approval, permission or generated card is fabricated.

## Pick-to-delivery handoff — 27 September 2026

Quentin confirms that picking all files completes his creative review. The delivery set now derives directly from those exact picks and displays the approval action without a manual stage flag. No approvals are created by this fix. Source-use holds remain visible and prevent release, independently of user authorization; do not interpret `can_approve` alone as upload readiness. Use `delivery_assets`, `delivery_ready`, exact-file QA, current approval and live release checks.

## Celebrity evidence

The header Celebrity button shows `celebrity_assessment` evidence and limitations. Optional additional asset role `celebrity` is 3:4 and binds its claim revision. No celebrity selection controls or new review tabs. See docs/celebrity-cards.md.

## Current story roles and daily limit

Routine jobs require a 9:16 still image with role `story`; selected short/feature jobs require role `video`. Set `story_plan.format` in the local manifest, with date/source revision, rationale and cost evidence. Existing explicit motion briefs retain their format. New unclassified jobs default to still under config. All three feed roles remain required. Video selection is capped at one perfume per posting date, counting features too; conflicting plans block delivery approval and invalidate its daily selection binding. The UI shows the actual required story role; stills do not need an audio stream. Other source, rights, file hash, duration, crop and approval checks remain.

# Local creative studio

Video reference details now show the temporal evidence level per docs/video-review-method.md. Separate machine assessments live in ignored `data/state/reference-analyses.json`, keyed by reference ID and matching `reference_fingerprint`; they are added to state after fingerprint calculation. Updating analysis must not alter the underlying reference record or erase its votes. A stale assessment fingerprint is ignored. Existing video references default to "Visual screening only · motion review pending" until an actual segment/full assessment is recorded. No new voting or approval form is introduced.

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
- Delivery shows the exact current picked files immediately; no separate draft-to-final promotion or repeated creative review is required. Legacy prepared finals remain supported when they have no superseding review. The approval button is at the top and becomes available when all required selections, formats, story plan and destination are valid. Optional extra appears only when selected/prepared; eligible celebrity cards are separate required additions, while verified matches awaiting portrait rights remain required and show their production blocker. Approval binds the selected IDs/hashes, source/creative evidence and destination. It does not clear source-use holds or certify technical QA. `delivery_ready` requires source-use clearance separately; automation also checks exact-file QA on every delivery candidate, including picked drafts. A changed pick/file/context invalidates approval. Live Drive verification and timing gates remain required before upload; uploader is not implemented here.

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
- `assets`: each has a unique stable `id` (path fallback for older records), `role` (`hero`, `notes`, `detail`, `extra`, `video`, `story`), `path`, `stage` (`draft` or `final`), `source_kind`, `reuse_cleared` plus source/provenance fields. Keep one current final per role. Register only actual files. Do not reclassify official source images as generated candidates.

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

The main overview fits the normal desktop/in-app viewport without scrolling. On narrow phones or short windows, allow scrolling to keep content accessible instead of clipping it. The main progress bar counts the four required roles with a current picked draft (exact file hash and source context checked by the server). Each role counts once, regardless of export count; superseded candidates and stale reviews do not count. Role buttons show Selected or To review and open the selected asset when available. Final-file count and delivery approval are separate indicators; a draft pick never finalizes files or authorizes delivery. Unmeasured values stay explicit; never invent note percentages or spend figures.

Current role vocabulary: Context hero, Scent studio, Scent notes, Story. Stable internal role IDs remain hero/detail/notes/video. Assessment 6 describes simple context, a richer studio arrangement of all verified disclosed scent elements, then a matching text/image list. Earlier assets retain their original revision bindings. No approval is transferred.

Sourced note pyramids can now show all layers and notes directly in the Scent profile tile, with small free-standing PNG cutouts. The manifest stores pyramid.source_id, pyramid.layers[].note_ids and notes[].preview_path; tier evidence stays separate from official note confirmation. No note is hidden after the third entry. Full conflicts remain in assessment details.

Local motion references may use media_path/poster_path under assets, with exact registered /media URLs and saved hashes. Only paths present in the recommendation catalog enter the serving allowlist, and Store.asset still rejects paths outside assets/outputs. Public HTTPS source links remain separate. Existing reference fingerprints and votes are preserved; no review vote is synthesized from chat.

## Motion brief and feature validation

The existing Scent & concept details can show the local read-only motion brief (no extra questionnaire). Manifest motion_brief.format defaults to short. A feature final must explicitly match video_format=feature on the asset and run 10–30s inclusive at 9:16; short remains strictly under 5s. Changing the plan or files invalidates delivery signature. This enables format checks only, not generation, budget enforcement, still-story delivery, or upload.

The Scent & concept motion brief shows a read-only landscape/story/feed crop diagram. Local multi-format exports use scripts/export_media.py; exports do not auto-register as approved drafts or bypass final review.

Current implementation update: `scripts/compose_image_set.py` now provides all five responsive scent-card layouts with complete tiers, transparent cutouts, left-aligned labels and no footer. It also applies exact logo overlays to shared image exports. See docs/media-exports.md. This supersedes earlier square-only/reflow-pending statements; all outputs still require review.

## Future automation switch
Production status now includes the future automatic-workflow control and a 24-hour default review-window explanation. It remains OFF and cannot be enabled until Quentin approves the workflow and production/delivery workers are verified. `/api/automation` uses the same loopback/origin/CSRF protections and optimistic version check. `automation-tick` persists exact-context review timers and separate policy-acceptance audit records; it never writes a human vote or uploads. See docs/automation-mode.md.


Portrait/audio update: the next-video details show the confirmed 9:16 master, conditional feed crops and audio brief. With video_audio_policy.required enabled, missing audio streams block final-set readiness. Stream presence is not listening QA; verify actual audible content, synchronization and fades separately. Existing silent draft files stay historical candidates, not silently converted into compliant finals.

The category lab now distinguishes actual rendered collections, the reusable bottle count, and the 70 layout examples. When a real collection exists it opens first. The examples reuse eight sample bottles and are not proof of historical bottle completion. Preview access remains limited to PNGs under the category-test and category-roundup output roots.
