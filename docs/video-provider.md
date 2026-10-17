## Automatic video release QA — 28 September 2026

The uploader must handle completed videos without an extra approval or an unavailable listening step silently holding the set. `scripts/video_qa.py` decodes each exact final file and measures audio signal, clipping and native resolution. Combine this with actual ordered-frame/product/crop/ending inspection and verified duration/geometry. Record `passed_automated` only with every required check, exact file/context hashes and the report hash. When audio listening or real-time playback perception is unavailable, explicitly retain those limitations as advisories; do not claim they occurred or that signal checks establish sound fit/synchronization. Any known defect, failed/missing technical or visual check, rejection/comment, changed bytes/context, invalid destination or timing remains blocking. This narrowly supersedes older mandatory-listening release holds in automatic mode; it does not weaken reference analysis or authorize paid retries. The scheduled desktop worker alone performs release, with its normal Mac notification and separate cloud status.

## Bounded feature support — 28 September 2026

The current one-shot adapter accepts exactly 4-second shorts or explicitly planned 12-second features, Seedance 2.0 / 720p / 9:16 / synchronized audio / one or two official product images / no input video. Reservations are $1 or $3 respectively, within the $20 planned budget; $10 remains protected. Current feedback, assessment, motion brief, exact plan and references bind the request. Unknown submissions cannot retry. The older four-second-only limitation below is historical. The Sauvage feature succeeded with 260,100 usage tokens, $1.8207 prepaid equivalent; submission authorization is consumed. Generation success is not completed sound or delivery QA.

## Automatic short video — latest 1 October 2026

At Quentin's request the day's selected short generates automatically. `scripts/seedance.py submit` accepts, besides an exact attended `pilot_video_authorization`, the `video_automation` policy in `config/workflow.json`. All of these must hold:
- the plan's job is the `video_job` of `data/state/day-plans/<date>.json`;
- the request id is `auto-<job>-<first 12 hex of plan sha256>`;
- the video is a 4–7 s short;
- at most $1.75 is reserved;
- no other automatic request exists for that posting day;
- the master switch is on.

The monthly cap, the reservation before the single POST, no retries and the uncertain-outcome rules are unchanged, and all of these are rechecked immediately before the POST.

Pricing evidence may be up to 7 days old in automatic mode.

## Prepaid balance snapshot removed — 14 October 2026 (r129)

Quentin: "remove the prepaid balance snapshot from the workflow". Neither automatic nor attended submission reads the balance, package name or package expiry in `data/state/byteplus-account.json`, and nobody refreshes a balance from the BytePlus console before submitting. That file stays unchanged; `seedance.py` reads only its `model_activation_verified` (must be `true`), at reservation and again just before the POST. A missing or unreadable file refuses the request, or marks a reserved one `not_submitted`. The `attended_quota_confirmation` waiver no longer exists; earlier confirmations stay in config history. `video_automation.balance_snapshot_max_age_days` and `min_projected_pack_tokens` are no longer read.

The only spending limit is the local USD ledger cap: min($30, `monthly_generation_cap_usd`, the $20 planned allowance), with $10 protected. BytePlus automatic billing is on, so once the packs run out or expire (25 December 2026) requests are billed at the on-demand rate until that cap. The ledger cannot see account activity outside this project. New receipts drop `balance_checked_at` and record `quota_basis: monthly_usd_ledger_cap`. The `pack_reserved` and `usage_tokens` columns are still written, as accounting only. Every other check is unchanged: exact model, mode and pricing evidence, plan/day-plan authorization, the 4–7 s ($1.75) and 12 s reservations, one video per posting day, duplicate and unresolved-request holds, the reservation committed before the single POST, the final recheck against fresh config, and no retries. Older balance wording in this file (attended pilot, account setup, first request) is history, superseded here.

## Attended HD/audio pilot — latest 27 September 2026

Historical pilot capability (current shorts use 4–7 seconds): the one-shot submitter then supported Seedance 2.0, four seconds, 720p, 9:16, synchronized audio, one or two original product image references, and no input video. Exact prompt/reference/plan hashes and current assessment/motion revisions are checked. One $1 reservation is committed before POST; duplicates and uncertain outcomes cannot retry. Fresh exact-mode pricing and prepaid evidence are required. Nine focused tests cover spending, unsupported modes, changed inputs/context, duplicate prevention and uncertain submission retention.

An attended request for Bois d’Argent fabric-reveal pass 3 succeeded: 720×1280, 4.04s, audio present, 87,300 tokens / $0.6111 equivalent prepaid usage. Four native crop drafts with scripted endings are local for review; sound listening and creative approval remain pending. Provider receipt and local ledger retain provenance. This supersedes earlier statements that HD submission is not implemented. General paid automation remains disabled, with no new purchase or automatic retries. Pricing evidence is scoped to this precise mode, not all HD/audio requests. The account page reports about 6.934M remaining pack tokens, with a T+3 reconciliation warning; reservations additionally subtract local usage conservatively. No real-time account-wide spending stop or autonomous quota feed is claimed.

Celebrity-use screening remains part of intake for every exact perfume; every proven match with cleared portrait gets an additional single-person card, without a weekly maximum. Current research and unresolved variants are cached locally and visible through the existing Celebrity control. Celebrity associations do not imply casting that person in the product video.

# Portrait-first video with sound — current contract, 27 September 2026

This overrides all earlier landscape-video and silent-video instructions. Every new video uses a clean 9:16 portrait master at minimum 720p, with sound. Generate the original bottle and real scene interaction together; authentic full-bottle and close-up references plus exact verified label wording guide fidelity but cannot guarantee unchanged letters. Review native frames and sound before finalization. Do not submit until exact resolution/mode/audio pricing, prepaid coverage and durable reservations are verified. No automatic paid retries, 480p tests or upscaling.

Story is the primary composition. Derive 3:4 feed and other useful formats by full-frame cropping at or below native pixels. Preserve bottle prominence in portrait; do not make it tiny simply to support 16:9. A 720×1280 source allows a 720×960 feed crop and 720×720 square only when all essential content survives. Wide output is conditional, not promised: stop/flag unsafe crops, never pad, stretch, or spend on another generation automatically. Per-shot framing can differ. For a centered 3:4 crop, y12.5–87.5% survives; actual reviewed bounds, not aspirational percentages, control export.

Request Seedance synchronized environmental/action sound with `generate_audio: true` and an explicit audio paragraph in each brief. Match the depicted world; no automatic speech, unrelated rain/birds/spraying, or obligatory music. A subtle original/licensed musical ending is optional, not yet selected. Carry sound into the identity card, fade naturally within the runtime, check actual audibility/sync/clipping and artifacts by listening. An audio stream alone is not completed sound QA. Replace weak audio separately using cleared assets if useful; do not regenerate good visuals just for audio. Current audio-capable HD submission is not yet enabled or price-verified.

Still images retain 4:3 landscape masters as the default for the studio composition and reusable scene, provided inspected crops preserve the subject and readable native detail. The 3:4 context hero can use a purpose-composed portrait source if a landscape composition compromises bottle scale; do not force every image through every ratio. Scent cards are re-laid-out per format with complete notes, never blindly cropped. All media can lose detail through cropping; images are not exempt.

Use the shared scripted ending: dissolve into a full-canvas colour card, name centered, perfume brand above, transparent Belle House logo below; logo and ending text use the same pure black or white. No inset footage. Short videos target 4s and stay below 5s; explicit features 10–30s. Review, budget ($20 planned/$10 buffer), source and delivery gates remain unchanged. Existing landscape/silent files retain original provenance and are not silently treated as compliant new versions.

---

# Seedance pilot — 27 September 2026

Use **BytePlus ModelArk Seedance 2.0**, model `dreamina-seedance-2-0-260128`, for the pilot. Quentin accepts starting with 2.0 and evaluating 2.5 later. Never upgrade automatically. Dreamina app subscriptions are separate from API access.

## Verified account and cost

Safari inspection confirmed seven unused Seedance 2.0 packs of one million pack tokens each, purchased by Quentin for $30.10 total, expiring 25 December 2026 at 23:59:59 UTC+8. The private account snapshot is in ignored `data/state/byteplus-account.json`. The packs offset 2.0, not 2.5. A later Safari reload confirmed 2.0 Activated; 2.5 remains inactive. The restricted `belle-house-pilot` API key is configured privately and a read-only task-list API check passed. No generation was submitted by the automation.

Published five-second 16:9 examples, without an input video:

| Native output | Seedance 2.0 | Seedance 2.5 |
| --- | ---: | ---: |
| 480p | $0.35 | $0.514 |
| 720p | $0.76 | $1.156 |
| 1080p | $1.87 | $2.843 |

These are benchmarks, not exact quotes for our four-second portrait clips. 2.5 is about 50% more expensive. At 480/720p without video input the rates are $7 versus $10.70 per million tokens; with video input they are $4.30 versus $6.40, but reference-video duration contributes to usage. A lower unit rate does not necessarily mean a cheaper job. Actual usage and each retry must be accounted for.

2.0 pack deductions use a conversion ratio: without video input, 480/720p consumes `7 / 4.3` pack tokens per billed token; 1080p uses `7.7 / 4.3`. Do not equate seven million pack tokens with seven million billed tokens in every mode. 2.5 is marked Generally Available; no evidence of instability was established. Its longer clips and additional editing/reference capabilities are not needed for the initial four-second hero animation.

Official sources: [pricing](https://docs.byteplus.com/en/docs/ModelArk/1544106), [pack rules](https://docs.byteplus.com/en/docs/ModelArk/2191775), [2.5 guide](https://docs.byteplus.com/en/docs/ModelArk/2607688).

## Setup and remaining gates

`scripts/byteplus.py status` reports local setup. `configure-key` accepts an existing key through a hidden terminal prompt and stores it under ignored `data/state/secrets` with owner-only file permissions. Never paste a key into chat, source control or the review website. `check` performs only an authenticated GET to the official task-list endpoint, does not generate, does not follow redirects and redacts provider error bodies. A successful check proves authentication, not model activation or pack coverage.

API base: `https://ark.ap-southeast.bytepluses.com/api/v3`. [API tutorial](https://docs.byteplus.com/api/docs/ModelArk/2298881). [Account keys](https://ai.byteplus.com/ark/region:ap-southeast-1/apikey).

Paid generation remains disabled. Model activation, credential setup and API authentication are verified. Submission/retrieval and enforceable budget accounting are pending. BytePlus automatic billing is enabled: the purchased pack is not a hard account spending cap. The user's $30.10 purchase does not authorize any further charge or increase the recurring $30 ceiling. Track the prepaid cash purchase separately from usage drawdown to avoid counting it twice. Before enabling submissions, reserve pack usage, refresh quota, block uncovered charges, and reconcile each result. Zero automatic paid retries.

For the first motion test follow docs/bois-dargent-motion-brief.md: original official bottle reference, a 16:9 landscape master, four seconds, warm timber and a visible shutter-shadow reveal. The current fresh-source policy does not feed earlier generated images back into the model. Export story/feed formats locally with separately composed endings. Start with one 480p preview and consider higher resolution only after review and a new cost check. In 2.0 a preview is a normal billed generation, not the native `draft` mode offered by other versions. Record native and exported resolution separately. Final image/video approval and Drive upload approval remain separate from draft picks.

### Runtime and activation check — 27 September, 12:01 UTC

The system Python failed TLS certificate verification. The bundled project runtime successfully completed the authenticated task-list GET with normal certificate verification intact:

```sh
/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 scripts/byteplus.py check
```

Use this runtime for provider work; never disable TLS verification or replace the key to address this certificate failure. The check remains read-only. Safari still showed Seedance 2.0 inactive. Its final activation dialog accepts the Customer Agreement, Service Specific Terms, GenAI Acceptable Use Policy and Video Generation Terms; Quentin confirmed acceptance in chat; activation was attempted but no success was verified. Only 2.0 is selected, future-model auto-activation and optional diagnostic retention are off. The activation confirmation was attempted after approval, but the dialog remained open and no success was verified. No video-generation POST has been submitted. Prepaid quota refresh and enforceable spend accounting remain required after activation.

## Connection verification

Key creation initially failed with `RoleNotExist` for `ServiceRoleForArk`. Quentin explicitly approved the displayed ModelArk cross-service authorization for TOS, VPC and Machine Learning Platform. After authorization, creation succeeded. The key permits only Dreamina-Seedance-2.0; access to all current/future models and custom endpoints is off. The credential is stored with mode 600 under ignored local state, never in Git. An authenticated GET of the video task list succeeded; this did not submit a video, consume generation credits or verify model activation. Sanitized evidence: `data/state/byteplus-connection.json`.

### Activation resolved — 27 September

After Quentin clicked confirmation, the dialog remained visible, but the table behind it showed Activated. Reloading Safari confirmed Dreamina-Seedance-2.0 remains Activated and the action changed to De-activate. The apparent failure was stale dialog feedback; the precise frontend cause is unknown. Do not ask for activation confirmation again. No generation request was submitted. Refresh prepaid coverage and finish enforceable accounting before enabling paid generation.

## First paid API pilot — 27 September 2026
Activated Seedance 2.0 and authenticated API confirmed. `scripts/seedance.py` implements a narrow four-second silent 480p 16:9 pilot path: exact plan hash authorization, original bottle input hash, durable SQLite $1 reservation committed before the sole POST, duplicate-request prevention, unresolved-job hold, monthly $20 planned ceiling with $10 protected buffer, prepaid quota/expiry checks and usage reconciliation. No automatic POST retries; errors retain reservations. General unattended generation remains disabled.

The balance evidence used for this first request was today's observed seven million pack tokens, with zero existing provider jobs confirmed immediately before submission. Browser package refresh was unavailable through coordinate control; do not mislabel it as a new quota reading. The one-shot path accepts evidence at most 24 hours old, debits conservative reservations locally, and cannot constrain separate account activity outside this project. Automatic billing is still enabled at BytePlus. A reliable fresh quota feed/provider hard stop remains a requirement for unattended production.

Task `cgt-20260927202505-9kfvx` succeeded: 40,594 completion tokens, $0.284158 equivalent prepaid drawdown at $7/M, not a new purchase. The returned 864×496 master has 97 frames at 24fps (4.041667 seconds, still under five). Stored locally in outputs/2026-09-28-morning/video-pass2. $1 reservation reconciled to returned usage. No retry or HD pass submitted. Cost records are data/state/video-spend.sqlite3; receipts contain expiring signed URLs and stay ignored.


### Native video quality and generative label fidelity — 27 September 2026
Quentin rejects further 480p paid tests and a universal scripted label-replacement approach. Use at least 720p for future generation after mode/access/cost checks. Keep the bottle generative for changing light, human handling and movement; compositing is an optional repair, not the default motion constraint. Original high-quality bottle photos and a separate authentic label close-up should guide the same exact variant. Spell out verified label wording and preserve its layout, font shapes, spacing and bottle curvature. Do not claim a prompt guarantees exact letters. Provide a deliberate readable product hold: enough bottle pixels, label facing camera, in focus, without a hand or glare hiding it. Natural occlusion elsewhere is allowed; reject invented or mutating lettering. Full temporal QA still applies, at native crop resolution.
Seedance 2.0 ModelArk documentation currently lists 720p, 1080p and 4K modes, plus first-frame and multiple image-reference controls. Model/mode restrictions and account/prepaid coverage must be verified before choosing a higher tier; generic capability tables are not evidence that our exact reference request works. No test POST solely to discover support. Sources checked: https://docs.byteplus.com/zh-CN/docs/modelark/2298881 and https://docs.byteplus.com/fr/docs/ModelArk/1520757 and https://docs.byteplus.com/pt/docs/ModelArk/2291680 .
`scripts/export_media.py` now caps every video output to its actual cropped pixels (even dimensions, exact target ratio), retaining full-frame crops and recording both requested and actual sizes. It rejects previously prepared upscaling plans at render time. Compose typography/logo at that actual output size. Image output settings are unchanged. Upscaling does not create detail; no automatic sharpening/AI upscaler can validate invented text. Examples with the current exact-ratio alignment: 1280×720 landscape yields a 396×704 story crop; 1920×1080 yields 594×1056. Native 720×1280 portrait retains far more story detail. Native portrait is recommended for story-first work, but the earlier landscape-master instruction has not silently been replaced; choose the main delivery orientation before the next paid request. Existing files and historical prompts remain unchanged.
The first 480p pilot is archived evidence. Its narrow submit path now rejects new 480p requests. HD submission/reservations still require implementation and verification; do not describe HD production as enabled.

## Authentic WEBP transport opt-in

Future perfume plans may set explicit `product_type: perfume` and `authentic_input_encoding_revision: lossless-png-webp-r1` for an official authentic original whose actual format is WEBP. Keep the original path/SHA identity binding. Encode only static upright RGB/RGBA pixels to PNG without resize, crop or color conversion, retaining ICC; both source and transport obey existing size limits. Submitted composition records both hashes and dimensions. Creative inputs remain JPEG/PNG. Unmarked plans retain historical bytes.
