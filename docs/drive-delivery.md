## Automatic uploads without AI — latest 28 September 2026

Quentin explicitly requested automatic upload of all current finished deliverables, including every format and revised bytes. `scripts/desktop_delivery.py` now owns release through the personal Google Drive desktop mount; no AI, browser or connector write is needed per upload. The local LaunchAgent checks every minute, independent of the review website. Read docs/desktop-delivery.md and the current worker status for actual installation/run evidence. Do not confuse configured code with a completed cloud upload.

Only accepted, QA-passed current exports are released; internal files, sources, credentials and rejected attempts remain local. Preserve the seven-day daily release policy and explicit current Monday onboarding exception. Check the source schedule read-only, all folder IDs and exact hashes. Replace existing bytes without changing their file identity; retain local reservations/backups and stop on uncertain changes. Local `handed_to_drive` and remote `cloud_verified` are separate. Google Drive must be running and syncing; the Mac must be awake. New perfume routes require a bound verified folder chain before release. Do not use the old connector write path alongside this worker. This supersedes statements that every upload requires an active Codex run or that no deterministic release worker exists. Generation automation remains separate.

> Current operational summary: [current-production-contract.md](current-production-contract.md). Read it before the historical sections below.

## Automatic replacement of delivered revisions — 27 September 2026

The connector delivery script now selects create versus in-place replacement automatically. Each output has a stable slot: posting job + role + export profile. A newly approved revision of that slot replaces the recorded Drive file ID, preserving its link, parent and sharing rather than creating another file. Existing filename hash suffixes are updated to the new content hash. Unchanged verified files are skipped. Role/profile fields are persisted for new transfers; older receipts are resolved only from the uploader's exact filename convention. Missing or ambiguous matches stop for reconciliation.

`next` may first return `status: needs_metadata` and the exact read-only metadata command. Execute that read with the personal connector and add `file_metadata[FILE_ID] = {"checked_at": "actual ISO timestamp", "metadata": <full response>}` to the evidence snapshot; then call `next` again. No write is reserved at that stage. Metadata and folder evidence must be current; a moved, missing, renamed, changed-size/type, trashed or observably modified file is not overwritten blindly. After verification, `next` reserves immutable replacement bytes and returns `google_drive_update_file` with `fileId`, `file_uri`, `name` and `mime_type`, without parent/sharing changes. Dispatch the returned tool, not an unconditional upload call.

Use the same `submitted` and `verify` commands for creates and replacements. Replacement responses must retain the expected Drive ID. Only successful metadata readback marks the new transfer verified and the previous receipt superseded; retain both histories. A reserved, submitted or uncertain operation blocks later revisions of that job until reconciled, even if their asset ID/hash changes. Never retry an uncertain write automatically.

This automates replacement selection during an active connected delivery run. Exact-file approval, source/framing checks, timing controls and the disabled unattended worker remain unchanged. Editing a local file alone does not authorize immediate remote replacement. No paid generation is involved.

## Full format families are delivered — latest 27 September 2026

Quentin explicitly requested every format of each approved creative version. Selecting a role identifies its current format family; delivery approval binds every existing export in that family, with exact file hashes. The delivery panel lists each format and counts exported files separately from the five creative-role picks. Do not include historical attempts, silently omit missing/rejected formats, or duplicate uploads already verified. All four pilot images have five formats; the portrait video has four safe crops, with no landscape export. The earlier primary-files-only delivery behavior is superseded.

# Drive delivery

## Current implementation

Approving a finished set atomically records exact-file approval and a durable `drive_deliveries` queue entry in the local dashboard database. The personal Google Drive connector uploads the approved bytes when an active Codex production run processes the queue. The local website itself has no connector credentials and does not run a standalone uploader. No browser is used for transfer.

The first Bois d’Argent set was uploaded on 27 September 2026: five exact approved files, four PNGs and one MP4, in `Monday 28-09-2026`, folder ID `1dnhy1zpQnubLZSJIvX-CSL-Nr6rwLvvf`. Each upload has a durable receipt and separate Drive metadata readback. General unattended timed release remains disabled; the current submit path admits only the explicitly authorized attended pilot before the onboarding exception expires. Future approvals can queue without being uploaded prematurely.

## Connector protocol

Use `scripts/drive_delivery.py` with the project Python runtime. Keep all evidence and receipts in ignored `data/state/`.

1. Verify the personal connector profile (`quentin.lechasles@gmail.com`). Fetch current metadata for the year, month, week, day and perfume folder. Verify every name, folder MIME and parent link back to the delivery root. List the complete perfume destination folder to check for duplicate names. Save this snapshot with its real `checked_at`, link ID, email, chain and listing. Snapshots expire after ten minutes.
2. Existing approvals can be queued with `enqueue JOB`. New website approvals enqueue automatically; neither action grants a new approval.
3. `next JOB --evidence SNAPSHOT.json` verifies current approval, hashes, source holds, authorized timing and live destination. It durably reserves one upload and makes a byte-identical staging copy **before** returning the exact create or replacement connector arguments. Execute through the personal connector. Never edit the staging copy or improvise another destination.
4. Save the entire connector receipt, then run `submitted TRANSFER --receipt FILE.json`. A transport failure, missing ID or interrupted POST remains reserved/uncertain. Do not retry upload automatically or delete the reservation. Reconcile the existing remote outcome first.
5. Fetch the returned remote file ID using metadata fields `id,name,mimeType,size,parents,trashed`. Save the receipt and run `verify TRANSFER --receipt FILE.json`. The helper verifies destination, name, byte size, MIME and ID. Local SHA-256 binds the immutable uploaded snapshot; metadata readback is not described as a remote checksum verification.
6. Repeat `next` for the remaining approved files. Verified receipts are skipped; after every file is verified the delivery becomes `uploaded`. A revoked/changed approval or changed bytes stops the next file. Already uploaded files remain recorded, not silently removed.

The website displays queued/uploading/uploaded status and verified file counts, with a Refresh upload status button. Approval is not an upload receipt. Every current format of the selected creative families is included. The first five-file delivery was incomplete and has been expanded by Quentin’s explicit request; existing receipts are retained.

## Source provenance

A separate, hash-bound `source-use-audits.json` can resolve a generated-output provenance hold without modifying reviewed bytes or forging a new review. Entries identify the exact asset/hash, factual basis and hashes of checked provider/reference/export evidence. Changing any referenced evidence invalidates that clearance. The current video audit confirms our successful Seedance image-reference request, generated sound, and deterministic export; it does not invent licensing of input product photographs or claim the agent completed human listening QA. Celebrity evidence remains advisory under Quentin’s separate explicit policy override.

## Still pending

General unattended timing/release orchestration and autonomous production are not enabled. A future worker must enforce the existing saved random delivery windows and seven-day lead, revalidate exact approvals and fresh destination evidence, and handle interrupted operations through reconciliation rather than blind retries. The one-perfume attended exception does not authorize early or bulk delivery of other queued jobs.

Existing primary-only approvals require an explicit exact-file scope extension (`authorize-formats JOB --basis ...`) before expanded uploads. This records the real chat authorization separately, never another website click or fabricated Pick. New website approvals record the full format scope automatically. Changed exports invalidate both the delivery signature and the stored scope digest.

The full-format correction was completed on 27 September: 24 verified files in the same day folder (20 PNGs and four MP4s). The first five receipts were reused, and 19 missing exports were added. No prior-generation attempts or source files were uploaded.

## Per-perfume routes and verified relocation (28 September)

Delivery now resolves a posting-job route beneath the day. Evidence must contain five ordered folders: year, month, week, day, perfume. The last name is `Slot - Resolved perfume name - DD-MM-YYYY`; the parent is the verified day ID. With `folder_policy.per_perfume`, a missing job route stops delivery instead of falling back to the day. Preserve date-key day records for ancestry.

For explicitly requested reorganization of existing verified deliveries, use `scripts/drive_reorganize.py reserve TRANSFER --evidence FILE --before FILE --basis TEXT`. It validates fresh personal identity, all ancestry and current source metadata, then persists a move reservation before returning `google_drive_update_file` with addParents/removeParents. Save the connector result; read metadata again and run `verify MOVE --after FILE`. Unknown outcomes require reconciliation, never blind retry. No bytes are copied or uploaded. Verified moves preserve original IDs and append relocation history to their delivery receipts. `reconcile JOB --basis TEXT` marks a new destination scope delivered only after all exact current exports have verified receipts there; it records explicit folder organization, not a new user Pick or approval. Later creative revisions still need their applicable approval and update those same IDs.
