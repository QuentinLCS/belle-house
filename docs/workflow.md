# Belle House: reviewed production workflow

Prepared 27 September 2026. Pilot budget: **USD 30 per month**. The user allows improving the visual direction; existing designs are references, not a locked template.

## Recommendation

Start with one perfume, two inexpensive direction candidates at most, then one finished set. Keep two human decisions: choose the direction; approve the finished set and destination. Automate administration and deterministic production steps. Do not ask for approval on every crop, filename or technical check. Once several sets pass consistently, reuse the approved direction for routine products and retain final upload approval.

The pilot is **Dior Bois d'Argent**, Monday 28 September, Morning, 9:00 AM. Its brief is a lifestyle question card with the fragrance as the focus, aimed at engagement. It is not automatically a three-image carousel: confirm the desired deliverables once. Proposed pilot set: one feed hero, one useful supporting card, one story adaptation; optional five-second motion version after the still is approved.

## Verified source findings

- The provided Google Sheets URL points to `Belle_House_Marketing_Schedule_Marketer_Updated.xlsm`. It is an Office workbook. It was downloaded, not converted or changed. Only `Posting Schedule` content was read; the other tab names were enumerated for discovery.
- Posting Schedule has 93 populated entries, 21 September–21 October 2026, three per day. Header row 4, data rows 5–97. Source modified time returned by Drive: 2026-09-26T09:42:46.481Z.
- 28 September: row 26 Bois D'argent Christian Dior Paris, 09:00; row 27 Gentleman Givenchy, 13:00; row 28 `Suavage Eau Forte Dior`, 19:30, boosted hero. Preserve raw wording; normalized spelling must be a local, verified mapping.
- Core fields: date, slot, product, content type, designer task, primary goal. Also retain time, Boost, Notes, Status and prices as constraints. Marketer Action is context only when it changes visual copy or CTA. Never undertake their marketing actions.
- Notes make the 5% offer conditional. The prices are source data, not permission to show a live discount. Omit discount badges until current eligibility is confirmed.
- Names such as `Gentleman Givenchy`, `Valentino Green`, `Gucci Flora`, `Prada Milano DAL 1913`, `MFK`, `Creed` do not reliably identify the exact SKU/concentration. Even precise names need the actual bottle/version verified.

## Export, folders and project memory

Use Meta placement specifications in docs/export-specs.md. Legacy Drive image dimensions are irrelevant to the new export contract. Feed masters are 1440×1800; Story masters are 1440×2560, with native video resolution recorded separately. Formats no longer need a separate approval round.

Approved hierarchy: year → month including year → full Monday–Sunday week → weekday + DD-MM-YYYY. Assign a crossing week to its Monday's year/month. See docs/folders.md. Legacy folders stay untouched.

Load memory/shared.md and the relevant memory/images or memory/videos records before every creative brief. Capture feedback, approved rules, exemplars, prompt versions and rejected attempts separately by medium. No visual style is approved yet. Keep all this memory in the private project repository, never in account/global memory.

Product clarification comments are now explicitly allowed under docs/product-clarifications.md. All workbook contents remain read-only. The personal connector account is now verified and folder writes work. The retained comment is visible in Drive preview but is unanchored; real cell attachment and reply roundtrip remain unverified, so routine sends are blocked; the existing D27 question must not be duplicated. Three pending questions are consolidated into one weekly draft. Quentin authorized native browser commenting and daily reply checks on 27 September; other Google work stays on connectors. See docs/product-clarifications.md for connector repair and simplified wording.

## Production stages

1. **Read and plan.** Check Drive metadata, download the current workbook only when changed, read the selected tab, build a seven-day queue. Record source row and content hash. Never write workbook contents. Product clarification comments are the sole authorized exception. Compare added/changed/removed entries; do not regenerate an unchanged job. Keep source snapshots separate from local reviews.
2. **Resolve the product.** Automatically research the exact perfume, concentration, bottle size/version and official packshot. Save original image, official URL and a real page screenshot with title/variant/size visible. Source the clearest Belle House logo from Facebook/Drive. Cache unchanged evidence; ambiguous product names still require clarification. Official pages establish manufacturer identity, while actual stock packaging is checked at review. Track permitted uses separately. See docs/product-sources.md.
3. **Prepare one brief.** Choose one scene, the copy, required formats, reference IDs, product asset and a cost ceiling. Show two written/composed directions before any paid rendering. Keep logo and text as separate layers. Use manufacturer sources for notes; never invent a note pyramid.
4. **Draft.** At most two candidates for the first perfume. Use reduced resolution/quality only if the provider exposes a cheaper mode. The built-in image tool does not expose a reliable dollar quote here; do not pretend a short prompt makes it cheaper. Account/API usage must be observable before automating spend.
5. **Human gate A: direction.** Quentin selects one direction and gives corrections. If both fail, summarize the cause and next proposed attempt; no automatic paid retry loop.
6. **Finish the set.** Edit the selected source rather than regenerate everything. Derive layouts/crops and compose exact logo/copy. A fresh full-quality render may change the image; it still requires final review. Generate a video only from an approved still and an approved motion brief.
7. **QA and human gate B: delivery.** Show all files together, at mobile size and with detail crops, plus cost and exact Drive destination/filenames and active image/video style revisions. Automated checks cover dimensions, type, decoding, duplicate hashes, missing assets and draft watermarks. Show the original bottle, official screenshot/link and generated candidate side by side. Human review covers stock packaging and bottle/label accuracy, aesthetic quality, Vietnamese copy, motion defects and loop seam. Approval must say which version/set may be uploaded.
8. **Upload and verify.** Re-read schedule and destination; if the brief, product, date or file hash changed, invalidate approval. Upload only approved hashes to the verified parent folder. Match existing file ID/checksum before retrying to prevent duplicates. Never silently overwrite. After upload verify parent, filename, size/checksum and return the actual Drive link. Record delivery locally. This is file delivery, not Facebook publishing.

Suggested local states: brief_pending → draft_ready → direction_approved → final_ready → approved_for_upload → delivered. Exceptional states: needs_product, needs_changes, budget_hold, source_changed, cancelled. Only Quentin can cause approval transitions. No response means waiting, even after the posting deadline.

## Budget and workload

At three daily posts, the inspected schedule contains 93 posts. $30 / 93 is about $0.32 per post before extra images, revisions and video. This is a pilot budget, not a credible promise of several bespoke generated images and videos for every slot.

Proposed allocation: $18 still generation, $6 selective video tests, $6 corrections reserve. Proposed first-perfume ceiling: $3 all-in. These sublimits are recommendations; monthly $30 is the only confirmed amount. Actual candidate count depends on verified quotes, not a fabricated number of credits.

Before each paid call: reserve its maximum estimated cost, including inputs/reference video, taxes where applicable and prior in-flight reservations. Enforce both job and calendar-month ceilings; log provider, model, settings, job ID, quote, reservation and actual charge. Never resubmit a timed-out request without checking its original job ID. Count paid failures unless a refund is confirmed. Warn at $24 and stop at $30. No silent fallback to another paid provider.

Codex subscription usage, cloud API billing and a video service subscription are separate; the $30 budget must include any purchased generation subscription. Planning checks also consume Codex usage, so run one bounded check daily, skip unchanged source files, and avoid repeated browser polling.

## Video strategy

Default to five-second single-shot vertical clips, with eight seconds only when useful. First use deterministic pan/zoom, subtle shadow/light movement or layered parallax from a finished still; this avoids extra video-model charges. Preserve the product and logo as stable layers. Do not call a simple zoom a seamless loop unless the reset is hidden or genuinely cyclic.

Quentin selected Seedance as the only generative video provider for the pilot, plus ordinary editing/compositing. Quentin will arrange the assessment subscription; no purchase by the automation is authorized. A second cheaper generator would add testing and style variation before we know whether it saves money. Use the same quality standard for simple and complex clips; complexity alone is not a model-selection rule. Its official page documents image/audio/video references. BytePlus is a first-party API route. This does not establish it as the cheapest provider for this account. Current documentation also mentions Seedance 2.5; selecting the newest model is not automatically better value. Compare a single approved brief and price per accepted clip before purchasing anything.

An inexpensive preview must use the same motion concept, but lower-quality/fast model results are not proof of full-quality fidelity. Render one short test, inspect label stability and first/last frames, then decide. Keep audio off unless required; add cleared audio later. No reverse playback for smoke/liquid simply to force a loop.

References should describe camera movement, lighting, material response, pacing and focal hierarchy. Build an original composition from those principles. A competitor film with a replaced logo is a poor creative foundation. Keep links/analysis in Git; only download/embed source media when permitted, and track allowed use separately from inspiration.

Sources checked 27 September 2026:
- https://seed.bytedance.com/en/seedance2_0
- https://docs.byteplus.com/en/docs/ModelArk/2191775
- https://docs.byteplus.com/en/docs/modelark/1544106?redirect=1

Exact account prices and automation access are **not yet verified**. No plan purchased and no video generated.

## Schedule and iteration

At **09:00 Asia/Ho_Chi_Minh once daily**, inspect replies for all active batches, check source changes and advance clear answers to local briefs. Stay quiet when nothing actionable changed. Friday is the default new-batch planning day: prepare the week beginning ten days later. The general rule is the first Monday on or after local today + seven days. Friday/Saturday/Sunday all skip the imminent Monday. Keep existing batches in local state when a new one opens; use `--normal-week` to prepare the buffered week alongside an active exception. Do not infer seven days of buffer merely from a week label: late new work is held for a user exception, while work already started remains active.

**Explicit onboarding exception:** Quentin requested 28 September–4 October 2026 despite the missing buffer. Its ID is `onboarding-2026-09-28`, approved 27 September, expires 4 October. The Bois d'Argent first brief therefore remains applicable. The exception permits intake/preparation for that named week only; it cannot waive product accuracy, spending limits, direction review or final hash/destination approval. Do not auto-publish missed slots or rush an unapproved asset to meet a deadline.

Future exceptions require an explicit user instruction naming the week (resolve relative dates when recording it). Save a distinct ID, Monday date, reason/authorization, approval date, end-of-week expiry and scope `planning_buffer_only` in config/workflow.json. Never renew or create an exception because a deadline approaches. Reject conflicting simultaneous defaults; select the intended batch explicitly. Historical records remain for audit after expiry.

One consolidated clarification thread per production week; no question-by-question notifications. Compose its short opening during the planning pass and persist it, without another model call. Reply polling stays daily even during an exception unless Quentin explicitly changes it.

The heartbeat prepares and monitors; it is not a guaranteed always-on server. Paid generation and delivery remain disabled until provider accounting, product/brand assets and the pilot direction are ready. Use the browser comment procedure and its verification gates; retain the pending grouping decision. Never run an access test from a heartbeat; each test requires fresh user permission. See docs/product-clarifications.md.

After each reviewed set, record the selected reference, prompt version, model/settings, accepted asset hash, rejected reasons, number of attempts and total cost per approved output. Convert repeated feedback into a versioned style guide. Do not change the global style automatically based on one rejection. After three accepted sets, assess whether routine direction reviews can be batched weekly; preserve the user's final upload review.

## What is implemented

- Read-only local importer, strict expected-header check, source hash check, row/slot IDs, brief fingerprints and changed/removed row detection.
- Local seven-day review queue, budget configuration, observed Drive inventory and initial reference catalogue.
- Project rules that prohibit workbook-content modification and unreviewed uploads, with a narrow authorized clarification-comment workflow.

## What remains to implement after the pilot decision

- Generation provider integration and enforceable cost-reservation ledger.
- Approved asset library, deterministic compositing/export templates, final review UI/approval ledger.
- Drive uploader with checksum/idempotency/readback verification.

There is deliberately no claim that the full production pipeline is running. The current script cannot spend generation credits or write to any remote service.
