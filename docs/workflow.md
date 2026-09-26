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

## Observed Drive contract and unresolved points

Root currently contains `September 21/09-27/09`. Beneath it are `20/09` through `27/09`. Only `20/09` held files when inspected; the other seven day folders were empty.

| Source filename | Actual pixels | Observation |
| --- | --- | --- |
| Campaign post (evening).png | 941 × 1672 | Approximately 9:16 portrait despite post name |
| Campaign Story Post (Evening).png | 1254 × 1254 | Square despite Story name |

The day `20/09` lies outside the parent week. Do not repair existing folders without a request. The next week crosses months (28 September–4 October), and no precedent or destination folder was present. Keep exact known names and IDs; the next week's name needs one explicit decision or a new observed folder. A slash is part of the Drive folder name, not an extra local path level.

Proposed export specification, **not yet approved**: feed PNG 1080×1350 (4:5, matching the hero instruction), story PNG 1080×1920, video MP4/H.264 1080×1920. Produce square output only when the actual publishing layout needs it. Do not upscale a low-resolution generation and call it new detail. If the chosen provider only supplies 720p, report that honestly and prefer a clean 720p export over misleading quality claims.

Proposed filenames preserve the readable type/slot pattern but distinguish a set: `Lifestyle post (morning) - 01.png`, `Lifestyle post (morning) - 02.png`, `Lifestyle Story (morning).png`. These are proposals, not an observed naming rule. Confirm once before first delivery. Internally use product/date/version in filenames and keep a manifest mapping to exact client filenames.

## Production stages

1. **Read and plan.** Check Drive metadata, download the current workbook only when changed, read the selected tab, build a seven-day queue. Record source row and content hash. Never write back to Sheets. Compare added/changed/removed entries; do not regenerate an unchanged job. Keep source snapshots separate from local reviews.
2. **Resolve the product.** Link exact perfume, concentration, bottle size/version and a verified packshot. Prefer client/supplier originals; official product pages are identity evidence, not proof that their image is licensed for upload into another model. Keep the original product pixels whenever feasible.
3. **Prepare one brief.** Choose one scene, the copy, required formats, reference IDs, product asset and a cost ceiling. Show two written/composed directions before any paid rendering. Keep logo and text as separate layers. Use manufacturer sources for notes; never invent a note pyramid.
4. **Draft.** At most two candidates for the first perfume. Use reduced resolution/quality only if the provider exposes a cheaper mode. The built-in image tool does not expose a reliable dollar quote here; do not pretend a short prompt makes it cheaper. Account/API usage must be observable before automating spend.
5. **Human gate A: direction.** Quentin selects one direction and gives corrections. If both fail, summarize the cause and next proposed attempt; no automatic paid retry loop.
6. **Finish the set.** Edit the selected source rather than regenerate everything. Derive layouts/crops and compose exact logo/copy. A fresh full-quality render may change the image; it still requires final review. Generate a video only from an approved still and an approved motion brief.
7. **QA and human gate B: delivery.** Show all files together, at mobile size and with detail crops, plus cost and exact Drive destination/filenames. Automated checks cover dimensions, type, decoding, duplicate hashes, missing assets and draft watermarks. Human review covers bottle/label accuracy, aesthetic quality, Vietnamese copy, motion defects and loop seam. Approval must say which version/set may be uploaded.
8. **Upload and verify.** Re-read schedule and destination; if the brief, product, date or file hash changed, invalidate approval. Upload only approved hashes to the verified parent folder. Match existing file ID/checksum before retrying to prevent duplicates. Never silently overwrite. After upload verify parent, filename, size/checksum and return the actual Drive link. Record delivery locally. This is file delivery, not Facebook publishing.

Suggested local states: brief_pending → draft_ready → direction_approved → final_ready → approved_for_upload → delivered. Exceptional states: needs_product, needs_changes, budget_hold, source_changed, cancelled. Only Quentin can cause approval transitions. No response means waiting, even after the posting deadline.

## Budget and workload

At three daily posts, the inspected schedule contains 93 posts. $30 / 93 is about $0.32 per post before extra images, revisions and video. This is a pilot budget, not a credible promise of several bespoke generated images and videos for every slot.

Proposed allocation: $18 still generation, $6 selective video tests, $6 corrections reserve. Proposed first-perfume ceiling: $3 all-in. These sublimits are recommendations; monthly $30 is the only confirmed amount. Actual candidate count depends on verified quotes, not a fabricated number of credits.

Before each paid call: reserve its maximum estimated cost, including inputs/reference video, taxes where applicable and prior in-flight reservations. Enforce both job and calendar-month ceilings; log provider, model, settings, job ID, quote, reservation and actual charge. Never resubmit a timed-out request without checking its original job ID. Count paid failures unless a refund is confirmed. Warn at $24 and stop at $30. No silent fallback to another paid provider.

Codex subscription usage, cloud API billing and a video service subscription are separate; the $30 budget must include any purchased generation subscription. Planning checks also consume Codex usage, so run once daily, skip unchanged source files, and avoid repeated browser polling.

## Video strategy

Default to five-second single-shot vertical clips, with eight seconds only when useful. First use deterministic pan/zoom, subtle shadow/light movement or layered parallax from a finished still; this avoids extra video-model charges. Preserve the product and logo as stable layers. Do not call a simple zoom a seamless loop unless the reset is hidden or genuinely cyclic.

Use Seedance for selected scenes that need organic motion. Its official page documents image/audio/video references. BytePlus is a first-party API route. This does not establish it as the cheapest provider for this account. Current documentation also mentions Seedance 2.5; selecting the newest model is not automatically better value. Compare a single approved brief and price per accepted clip before purchasing anything.

An inexpensive preview must use the same motion concept, but lower-quality/fast model results are not proof of full-quality fidelity. Render one short test, inspect label stability and first/last frames, then decide. Keep audio off unless required; add cleared audio later. No reverse playback for smoke/liquid simply to force a loop.

References should describe camera movement, lighting, material response, pacing and focal hierarchy. Build an original composition from those principles. A competitor film with a replaced logo is a poor creative foundation. Keep links/analysis in Git; only download/embed source media when permitted, and track allowed use separately from inspiration.

Sources checked 27 September 2026:
- https://seed.bytedance.com/en/seedance2_0
- https://docs.byteplus.com/en/docs/ModelArk/2191775
- https://docs.byteplus.com/en/docs/modelark/1544106?redirect=1

Exact account prices and automation access are **not yet verified**. No plan purchased and no video generated.

## Schedule and iteration

Daily 09:00 Asia/Ho_Chi_Minh: read-only preflight for the next seven days; notify only on changed briefs, missing inputs, a newly urgent deadline or a review ready for Quentin. Start a job roughly 72 hours before posting, review the draft by 48 hours, and target final approval/delivery by 24 hours. The 28 September pilot is already inside that normal lead time; flag urgency without bypassing review.

Read-only daily monitoring is the first automation. Paid generation and delivery remain disabled until provider accounting, product assets, brand assets and the pilot direction are ready. A chat heartbeat runs locally and requires the computer/app to be running; it is not an always-on server or a guaranteed deadline service. See https://learn.chatgpt.com/docs/scheduled-tasks .

After each reviewed set, record the selected reference, prompt version, model/settings, accepted asset hash, rejected reasons, number of attempts and total cost per approved output. Convert repeated feedback into a versioned style guide. Do not change the global style automatically based on one rejection. After three accepted sets, assess whether routine direction reviews can be batched weekly; preserve the user's final upload review.

## What is implemented

- Read-only local importer, strict expected-header check, source hash check, row/slot IDs, brief fingerprints and changed/removed row detection.
- Local seven-day review queue, budget configuration, observed Drive inventory and initial reference catalogue.
- Project rules that prohibit Sheet modification and unreviewed uploads.

## What remains to implement after the pilot decision

- Generation provider integration and enforceable cost-reservation ledger.
- Approved asset library, deterministic compositing/export templates, final review UI/approval ledger.
- Drive uploader with checksum/idempotency/readback verification.

There is deliberately no claim that the full production pipeline is running. The current script cannot spend generation credits or write to any remote service.
