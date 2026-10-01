## Facebook Posts and year-first months — latest 29 September 2026

The former `2026` folder is now the shared `Facebook Posts` folder (same Drive ID). All years coexist underneath it. Use `Graphic Designs / Facebook Posts / YYYY-MM - Month YYYY / DD-MM-YYYY to DD-MM-YYYY / NN - Weekday DD-MM-YYYY / NN - Slot - Resolved perfume - DD-MM-YYYY`. For example `2026-09 - September 2026`, `2026-12 - December 2026`, `2027-01 - January 2027` sort chronologically. No extra year folder. Weeks still belong to the month/year of their Monday, including crossing weeks. Flat reusable libraries remain siblings of Facebook Posts. This supersedes all historical year-folder and MM-only month rules below.

Use `scripts/folder_names.py` for future routing. Existing month folders are renamed in place by `scripts/migrate_facebook_months.py` under the desktop delivery lock, preserving IDs/inodes with collision checks, backups, a durable journal and updated transfer paths. An incomplete migration holds delivery. Do not copy folders or bypass current file/parent/QA/timing checks. The former temporary year alias is removed now that Facebook Posts is the canonical hierarchy.

## Default six-perfume collections — 29 September 2026

Quentin adopts the rounded artwork-left / perfume-list-right layout as the default for real theme collections. Select exactly six distinct, source-backed matching perfumes from the full Posting Schedule; artwork left, six fixed rows right, question above, theme title at the artwork bottom over its dark gradient, 32px rounded corners, visible theme gradient and authentic brand logos. This supersedes earlier universal eight-bottle rules. The eight-bottle renderer remains available as `render_ring` or an explicit `layout: ring`; it is not the default.

Replace the six existing real collections in place through the desktop worker, preserving question folders, filenames, Drive IDs and release history. The explicit layout migration keeps six from the previously source-backed selection and records all original eight in history; do not silently erase their past exposure counts or count a revision as another release. Complete current-file visual QA is required before replacement. All existing examples, their files and their nomination manifest remain unchanged, as Quentin explicitly corrected. Do not rerender or upload examples for this adoption. Future real collections share the existing one-per-week quota and timing policy. No model calls are needed for this reflow.

## Chronological folder names — latest 28 September 2026

Sort managed schedule folders by name using fixed numeric order: `01 - Monday DD-MM-YYYY` through `07 - Sunday DD-MM-YYYY`; inside a day, `01 - Morning - Brand Perfume - DD-MM-YYYY`, `02 - Midday - ...`, `03 - Evening - ...`. Year (`2026`), padded month (`09 - September 2026`) and week (`28-09-2026 to 04-10-2026`) names already sort correctly within their parents and stay unchanged. Crossing weeks still belong to Monday's month/year. This supersedes unprefixed day/slot names. Flat reusable libraries keep their existing names.

Use `scripts/folder_names.py` for every new route. Existing managed folders are renamed in place under the desktop worker lock, with verified Drive IDs, collision checks, backups and a durable migration journal; reconcile saved routes, verified chains and receipt paths together. Never create replacement folders or copy deliverables to implement a rename. An incomplete migration holds delivery for reconciliation. Preserve historical source/media QA and user decisions; automatic acceptance may re-evaluate the same media against the renamed, same-ID destination. The team's unrelated legacy week stays untouched.

## Reusable bottles

The existing worker also runs `category_delivery.py` for the flat `Graphic Designs / Perfume Bottles` library. It inventories this folder before writes, holds unknown files, uploads only source-bound QA-passed PNGs, and replaces revised bytes under the same ID. Category readiness is separate from bottle readiness. All produced jobs must be linked to a stable exact-presentation catalog entry. Run `scripts/bottle_library.py inventory` before intake and weekly planning. Internal prompts and QA contact sheets never upload.

## Theme collection delivery folders — 28 September 2026

Eight-perfume theme posts go in `Graphic Designs / Theme Collections`, a sibling of `2026` and `Celebrities`. Real finished posts are flat in this base folder, named with date, theme, plan ID and format; do not create per-theme or per-week subfolders. Reusable transparent bottle cutouts use the flat `Perfume Bottles` library.

Quentin explicitly authorizes sharing layout-test examples in the one subfolder `Theme Collections / examples`. The existing desktop worker handles a separate exact-hash nomination manifest (`data/state/category-examples.json`), never the production roundup ledger. Keep visible test banners and EXAMPLE filenames: random demo bottles are not scent recommendations. Examples do not receive production acceptance, bypass real-post QA, satisfy stock/category eligibility or change appearance counts. Unnominated tests, sources and internal reports remain local. This narrowly supersedes the earlier absolute prohibition on delivering category tests; real posts still reject all demo assets. Future examples need deliberate nomination, not automatic upload of the entire test directory. The current shared sample is Fire Angel, Storm Angel and Mist Angel in square only. No new scheduler, model call or connector upload. Reserve folders and bind Drive IDs; preserve file identity on revisions and distinguish desktop handoff from verified cloud delivery.

## Separate celebrity library — 28 September 2026

Quentin requests an additional reusable celebrity library outside the yearly schedule folders. Keep the scheduled originals and mirror all current celebrity-card formats to `Graphic Designs / Celebrities`, with no subfolders. Use `Person - Perfume - YYYY-MM-DD - Slot - Format.png` filenames so every celebrity image is visible together and separate campaigns remain identifiable; source portraits, old attempts and internal evidence are excluded. This does not change celebrity research, quality checks, source claims or permissions.

The existing desktop worker calls `scripts/celebrity_library.py` after normal release. It only mirrors current accepted, QA-passed celebrity files whose exact bytes have already been released through the verified scheduled destination. This prevents the library from bypassing delivery timing. Folder creation is reserved locally, then bound to Drive IDs; unknown collisions, moved/replaced folders or uncertain writes hold for reconciliation. Library copies have independent `library:celebrity:<format>` receipt slots; revisions replace both copies in place without changing their respective IDs. No model calls, manual connector uploads or additional scheduler. Mac notifications identify real library batches; handoff and cloud readback remain separate. The temporary supervised-production hold leaves this uploader active.

## Scent-card photo choices — 28 September 2026

For each perfume, deliver the full scent list paired separately with all three current product photographs: context hero, scent studio, and the distinct third scent photograph. Each pairing receives all six current image formats, including collage-wide. This supersedes exclusive use of the third photograph in the scent card, not the requirement to create/export that third photograph. Reflow existing clean masters, complete sourced notes/descriptors and fixed spacing with scripts; no new model call for pairings or formats. Keep the bottle inside each panel and inspect all layouts. Celebrity editorials and rejected/historical attempts are not product-photo pairing sources.

The original third-photo cards retain `04-scent-list-<format>.png` and their Drive IDs. Additional choices use `04-scent-list-with-context-<format>.png` and `04-scent-list-with-studio-<format>.png`. Notes companions are explicitly bound to the current notes family; separate variant slots allow updates without overwriting another pairing. Count this as one scent-list creative role and all 18 deliverable files. Fresh exact-file QA/provenance precedes automatic acceptance and scheduled desktop delivery; no fabricated clicks or manual connector uploads.

## Automatic video release QA — 28 September 2026

The uploader must handle completed videos without an extra approval or an unavailable listening step silently holding the set. `scripts/video_qa.py` decodes each exact final file and measures audio signal, clipping and native resolution. Combine this with actual ordered-frame/product/crop/ending inspection and verified duration/geometry. Record `passed_automated` only with every required check, exact file/context hashes and the report hash. When audio listening or real-time playback perception is unavailable, explicitly retain those limitations as advisories; do not claim they occurred or that signal checks establish sound fit/synchronization. Any known defect, failed/missing technical or visual check, rejection/comment, changed bytes/context, invalid destination or timing remains blocking. This narrowly supersedes older mandatory-listening release holds in automatic mode; it does not weaken reference analysis or authorize paid retries. The scheduled desktop worker alone performs release, with its normal Mac notification and separate cloud status.

# Automatic local delivery

The user requested on 28 September 2026 that uploads happen automatically without an AI run, including every current finished image/video format and replacements. The transport is the already-signed-in personal Google Drive desktop application, not Codex connector calls. The user's My Drive shortcut points to the existing Belle House Schedule folder; no sharing changes or copies of the shared folder are required.

## Trigger

`com.quentin.belle-house-delivery` is a macOS LaunchAgent. It invokes `scripts/desktop_delivery.py tick` every 60 seconds and at login/load. A file lock and launchd prevent concurrent runs. Installation saves the discovered ffprobe directory in the LaunchAgent PATH so video validation works outside an interactive shell; a missing ffprobe blocks explicitly instead of silently skipping video sets. The website and Codex can be closed. The Mac must be awake, the user logged in, and Google Drive desktop running. Drive requires connectivity and unpaused sync to complete cloud transfers. This does not make generation autonomous and does not spend AI credits.

Each run evaluates automatic acceptance for complete, current QA-passed sets, queues their exact format families, checks the release policy, reads the synced XLSM's Posting Schedule without writing or executing macros, and releases eligible exports. Inaccessible files or changed schedule entries hold delivery. The read-only source is a Drive-synced view, not a claim of an independently fresh API response when Drive is offline.

Normal batches have one persisted random release time between 09:00 and 11:00 Vietnam time. The entire window must be at least 168 hours before the earliest scheduled post; otherwise it moves to the previous day. Unknown post times use midnight. A changed schedule holds the old plan rather than rerolling. Missed windows hold; there is no bulk catch-up. The existing onboarding exception permits the explicitly requested current Monday backlog immediately. It does not exempt future dates.

## Files and replacement

Only current accepted `delivery_files` under `outputs/`, in PNG/JPEG/MP4, are candidates. Rejected drafts, historical attempts, sources, credentials, workbooks, cost planners and internal project files are excluded. All format families remain complete. A comment/rejection, changed hash/context, missing QA or invalid route holds the affected set. The acceptance switch remains effective before every write.

The worker checks the personal account mount and Google Drive item IDs for the delivery root and every year/month/week/day/perfume folder. `verified_chains` binds prepared routes. New routes must be prepared and bound before release; the worker never guesses or creates a replacement folder because one is missing.

For an existing delivered slot, the worker verifies file ID and previous exact bytes, creates a local backup, and writes the new bytes into the same file without replacing its inode. Readable role-format filenames are used. A legacy name is migrated with an exclusive rename only after checking the old exact bytes and Drive ID; the same inode/ID must survive. Collisions or uncertain rename state hold for reconciliation. Current hashes live in receipts, not filenames. Files with unknown previous state, concurrent changes, interrupted writes or duplicate receipts stop for reconciliation. No blind retries or deletions.

Before any write, the exact bytes are snapshotted and a reservation is committed. The reservation records each phase (`reserved`, `renaming`, `renamed`, `writing`) and the destination inode before the destination changes.

Recovery: if a write fails, or the process dies mid-write (the next tick finds the `reserved` row under the lock), the worker inspects the destination without retrying. A torn in-place replacement is restored from the verified backup into the same file only when the inode and Drive ID still match and the current bytes, read through the same open descriptor, are exactly what this interrupted write leaves (new bytes up to some point, old bytes after it); anything else, such as a manual edit, is left untouched. A completed-but-unrecorded write, an unchanged destination, a partial new file or an interrupted rename is left untouched and described in the receipt's `recovery` field. Every case becomes `needs_attention`, which holds that set until reconciled; Drive may already have synced intermediate bytes.

Timing exceptions (`desktop_delivery.immediate_exceptions`) must have `id`, `jobs`, a `basis` quoting the user instruction, a timezone-aware `expires_at` and `scope`. Use `exact_signatures` (with one review signature per job) for exact reviewed corrections, or `all_revisions` only when the instruction covers later revisions. Malformed grants never apply and are listed as ignored in the dashboard.

Retention: after a verified handoff the duplicate upload snapshot (`content`) is deleted immediately; the backup of the replaced Drive bytes (`previous-content`) is kept for `desktop_delivery.staging_retention_days` (default 14). Unresolved transfers are never pruned. The worker log records only changed results and rotates to `desktop-worker.log.1` above 5 MB; the per-minute heartbeat is in `desktop-delivery-status.json`. Repeated ticks skip completed identical handoffs. Changed revisions replace the same slot. Old connector receipts remain history; the connector write path is blocked while this transport owns delivery, preventing competing uploaders.

## Status and control

Local exact-byte readback records `handed_to_drive`; this means the Google client owns the upload. It does not falsely claim a cloud checksum/readback. Optional connector/API readback can mark `cloud_verified` when ID/name/parent/size match; these read calls do not perform the upload. New files obtain their Drive ID from the signed-in desktop filesystem on a later tick. Offline/paused Google sync remains Google's queue and can delay upload beyond the planned release; inspect its sync status for cloud completion.

Use the project runtime `.venv/bin/python` (see README).

- `.venv/bin/python scripts/desktop_delivery.py check`: plans and validates, never writes into Drive. It still records acceptance decisions and release-day plans in the local database.
- `.venv/bin/python scripts/desktop_delivery.py tick`: processes due accepted files.
- `.venv/bin/python scripts/desktop_delivery.py status`: latest worker result.
- `.venv/bin/python scripts/desktop_delivery.py install [--python PATH]`: installs/updates the LaunchAgent with that interpreter (default: the one running the command). It waits for the delivery lock so no transfer is interrupted, refuses interpreters lacking Pillow/openpyxl/numpy, warns about cache-managed runtimes, and first runs a one-shot launchd probe (`probe-access`) with the new interpreter: the live worker is only replaced if that probe can read Google Drive (macOS grants Drive access per binary). If `launchctl bootstrap` fails, the previous agent is restored.
- `.venv/bin/python scripts/desktop_delivery.py replan-day --day YYYY-MM-DD --basis "why"`: after a posting day's schedule changed (status `schedule_changed`), replaces its release plan. The old plan is kept in `delivery_release_replans`. The new plan follows normal rules, so a window that already passed stays `missed_window`; this is never a catch-up.
- Stop every upload with the master switch `automatic_upload_enabled: false` in `config/workflow.json` (checked before every single write, for scheduled sets and all libraries). `desktop_delivery.enabled: false` stops the worker as well. Existing bytes already handed to Google are not retracted. The dashboard's Production status panel shows both switches.
- `launchctl bootout gui/$(id -u)/com.quentin.belle-house-delivery` unloads the local scheduled trigger.

Credentials stay managed by Google Drive desktop. No token extraction or second OAuth grant is used. Local receipts, backups, source reconciliation and logs remain ignored under `data/state/`.

Google documents shared-folder shortcuts and desktop synchronization in [Drive shortcuts](https://support.google.com/drive/answer/9700156) and [Drive for desktop](https://support.google.com/drive/answer/10838124).

## Mac notifications

Quentin enabled native Mac notifications on 28 September. A real nonempty upload/replacement batch sends a single “Belle House · Upload starting” notification naming the perfume and file count immediately before writing the first file. Empty one-minute checks and read-only checks stay silent. An unchanged batch is not announced again; blocked-worker alerts are deduplicated by reason. No sound is requested. Notification failures are recorded but cannot break upload delivery.

The sender uses macOS display notifications; system notification settings or Focus may suppress banners. Receipt status `submitted_to_macos` means the operating system accepted the request, not that the banner was seen. Notification text never claims that cloud synchronization has completed. Set `desktop_delivery.notifications.enabled` to false to turn these notifications off. The existing LaunchAgent reads this configuration and code each run; no extra scheduler is needed.

## Distinct scent photographs, collage exports and readable files — 28 September 2026

The scent card now has its own freshly generated photograph: same palette/lighting family as the scent studio, different composition. Do not reuse the hero or studio photograph. Bind `notes_source`, its hash and both `paired_photo_sources`; the compositor rejects reused pixels. Also export the third photograph as a standalone additional image in every supported format, alongside the complete reflowed scent card. Keep sourced sensory descriptions and all note labels.

Add `collage-wide` (2:1) for the supplied Facebook wide top tile; use `square` (1:1) for bottom tiles. This is a placement option, not a guarantee of Facebook's collage algorithm. Keep core formats. Frame the single landscape master to support every intended crop; hold an incompatible source rather than generating a separate image for each format. Never pad or cut the bottle. Existing celebrity/video families retain their separately reviewed safe formats.

Delivery names use role and format: `01-context-feed.png`, `02-scent-studio-collage-wide.png`, `03-scent-photo-square.png`, `04-scent-list-square.png`, `05-celebrity-story.png`, `06-video-story.mp4`. Product/date/slot remain in the enclosing perfume folder. Exact hashes belong in receipts. Renames must preserve verified Drive identity, avoid collisions and be recorded; revised bytes replace that same file. Automatic acceptance and the scheduled desktop worker remain responsible for release after current QA, timing and destination checks. No routine manual review is required; integrity verification remains automated.

Render all future photo pairings with `python scripts/compose_image_set.py <spec> --notes-pairings`. Bind `paired_photo_bindings.context` and `.studio` to current clean source paths, SHA-256 and inspected subject boxes; the distinct third source stays in `notes_source`. Use a new output revision. Register the two companion families under the current notes primary; keep exact-file QA and source audits for every export.

## Independent library delivery during workbook hydration failure

A Google Drive File Provider read error on the source workbook holds all scheduled campaign delivery and celebrity mirroring. The same worker may still reconcile IDs and release independently source-bound, QA-passed bottle-library files, examples and category collections under their own destination and timing checks. No stale workbook fallback is used. A `partial` status exposes the schedule failure and separate library outcome; no new scheduler or connector write is introduced.


### Descriptive format filenames — 29 September 2026
Keep the role prefix and use `Facebook - Collage left - 2x3`, `Facebook - Collage top - 2x1`, `Square - 1x1`, `Portrait - 3x4`, `Portrait - 4x5`, `Story - 9x16`, or `Landscape - 16x9`. Portrait options remain useful for standalone posts; collage slots need matching aspect ratios. Existing receipt-bound files are renamed in place by the desktop worker, preserving IDs and collision checks.

The same descriptive format labels apply to the flat Celebrities archive. Reuse `desktop_delivery.format_label` so scheduled copies and library copies cannot drift. Naming updates preserve existing file IDs and exact content; do not rename internal source/master paths or historical prompts.

### Staged image delivery when the required video is absent — 29 September 2026
`desktop_delivery.release_images_while_video_pending` allows a complete current image set to advance independently of an absent required video. Every required image role, all its format families, exact-file QA, source checks, destination, feedback and normal timing must still pass. Missing images, malformed exports, pending/rejected image feedback or source holds do not qualify. An existing unready video is not silently discarded by this rule.

The dashboard keeps full-set `delivery_ready` false, exposes `delivery_partial` and the pending video, and separately reports `delivery_batch_ready`. Automatic acceptance binds only the exact image files. Adding the video changes the review signature and requires its own current QA/acceptance; the worker reuses unchanged image receipts and adds the video formats without duplicating images. This does not waive video production, spending controls, or release timing. Never report an image-only handoff as completion of the whole post.

### Celebrity archive mirrors the accepted dated files
The flat Celebrities archive is mandatory for every delivered celebrity card, in every delivered celebrity format. It mirrors the same accepted exact files after the dated originals acquire Drive IDs. It must not reapply a separate first-person-use-only eligibility gate: campaign associations and advisory source policies use the same editorial decision as the dated route. Association metadata is not upgraded or fabricated by copying. Current acceptance, feedback, source revision, QA, original hash/ID, archive destination and independent same-ID replacement checks remain required. Pending or failed mirroring is incomplete delivery, not a completed two-destination handoff.

### Isolate preflight failures by perfume — 29 September 2026
A missing/moved destination or invalid file plan holds that perfume with `held_preflight` and its specific reason. No files from that set are written. Continue checking unrelated accepted sets rather than letting an old destination starve newer revisions. Keep the one-changed-posting-day-per-tick limit. Failures during writes still stop the run for reconciliation; this does not authorize uncertain retries or alternative destinations.

The existing 2026 folder was externally renamed `Facebook Posts` (same ID `1tpknknlT_OKJ8E4RlufRzhCRbBBVcjrx`). The verified `year_folder_aliases.2026` configuration follows this same folder; all month/week/day/perfume identities still validate. No directory is created, copied or renamed to reconcile this change. Other years retain normal names. This is a specific verified alias, not permission to follow arbitrary similar folder names.
