# Belle House reviewed production workflow

Current decisions, 27 September 2026. This document supersedes the earlier comment-driven workflow and 4:5 feed default.

## Intake and product selection

Read only Posting Schedule in the original XLSM through the personal Drive connector; never convert it, execute macros or modify contents. Keep raw source wording and snapshots locally. Compare hashes/revisions so unchanged briefs do not regenerate.

Automatic source comments and reply polling are cancelled. Draft picks, passes and comments live in the local website (docs/dashboard.md); provider setup stays outside creative review. Historical comments remain untouched; no cleanup or new tests.

For an imprecise product name, research plausible candidates matching the given brand/name and randomly choose one, as requested by Quentin. Persist the candidate list, chosen variant, source URLs and selection reason locally; do not randomly switch on every run. Use a prior matching selection when possible. Do not label the chosen SKU as verified shop stock. The user can flag a mismatch in a draft comment. Once selected, preserve that variant's real bottle, concentration, label and cap, and verify its scent notes from authoritative sources. Do not invent facts from a random choice.

## Confirmed creative scope — scent-led scenes, 27 September 2026

Quentin explicitly allows broad creative freedom: studio, nature, lived-in interiors including bathrooms, feminine styling, fruit arrangements, gardens and abundant botanical scenes when appropriate to the perfume. References inspire rather than prescribe. Neither minimalism, an abstract studio, one prop nor a fixed palette is a house rule. The previous sculptural-studio suggestion remains an experiment, not a restriction.

The image must evoke the verified scent honestly and make its character recognizable. Ground scent-signifying flowers, fruits, woods and other materials in reliable descriptions of the exact variant. Avoid decorative ingredients that imply unsupported notes. Distinguish an olfactory note/accord from literal formula ingredients; use botanical symbols thoughtfully. Settings, baskets and atmosphere may be storytelling devices, but their combined impression must not misrepresent the fragrance. A faint supporting note should not automatically dominate the scene.

Aim for commercial appeal with a clear product focal point and truthful scent character. Richness is allowed; more props are not automatically better. Choose the scene's density to serve the idea, keep the bottle/label recognizable, and maintain coherence within the image/story set. Consistency comes from considered art direction, faithful products, branding and execution quality, not identical settings. No visual approach has proven sales performance here; distinguish taste votes from conversion evidence. Compare actual performance when data becomes available rather than promising that a style sells.

This confirms creative latitude, not a new generation request, final draft approval, blanket feminine positioning, budget override or upload authorization.

## Active generation inputs

Read docs/generation-inputs.md and its linked current templates/brief before production. Historical briefs and executed prompts do not drive new outputs. The current contract is 2026-09-27-r3.

## Each perfume set

| Deliverable | Required | Shape | Direction |
| --- | --- | --- | --- |
| Context hero | Yes | 3:4 | Fragrance-appropriate mood/environment; constructed scenes and interiors are allowed |
| Scent-notes card | Yes | 1:1 | Notes verified for the selected variant |
| Studio/detail or flatlay | Yes | 1:1 | Distinct controlled product composition with selected verified scent cues |
| Extra existing image | Only if a good fit is found | Suitable crop; default 1:1 | Same visual mood; don't generate solely to fill a slot |
| Story video | Yes | 9:16, strictly under 5 seconds | Match the hero theme; target 4 seconds |

Reference research first for **both stills and video**, following docs/reference-sources.md. Prefer official campaigns and original creator portfolios; supplement with accessible Behance projects and films. Skip blocked sources and reuse cached references; Pinterest is removed from the active workflow. Find useful existing content, inspect the original source and permitted reuse, then generate only the remaining gaps. Discovery is not evidence of a reuse license. Keep inspiration references separate from deliverable media. No logo-swapped copy of another company's finished advertisement. No requirement to generate every image when usable content exists.

Suggested viewing order is context hero → studio/detail → notes. Keep exact bottle/concentration/size, palette, light character and branding coherent while giving each image a different function. Notes cards use top/heart/base only when sourced; otherwise use unordered disclosed notes. Colourful and abundant scenes are allowed when justified by the fragrance.

The story video is now part of every intended set. A provider may require generating a longer source clip and trimming it; record actual paid duration/cost and final exported duration separately. Simple editing/compositing from an approved hero may be appropriate when it matches the intended quality. Do not call a visible-reset zoom a seamless loop.

## Review and production

1. Load project-only shared/image/video memory and current website state/events, including reference likes/dislikes and comments on the Inspiration tab. Prepare one perfume first.
2. Prepare/update the perfume’s source-backed Scent & concept assessment (docs/scent-assessments.md): disclosed notes versus formula ingredients, unknowns, and the justification for each visual choice across the whole set. Source and verify the selected bottle and authentic Belle House logo. Keep official URL, original bottle image and genuine page screenshot. Preferred logo is assets/brand/belle-house-logo-master.jpg, supplied by Quentin.
3. Cache accessible campaign/creator candidates and source evidence. Mark search-discovered links as To inspect until viewed; make no fictitious approval/reuse claims.
4. Infer a consistent brief from project-local accepted/rejected examples and draft comments, separately for images and videos. Prepare actual candidates without asking for a direction dropdown or free-form brief. For the first pilot there is no learned style yet: use a tentative baseline and learn from review. Show actual drafts with Pick, Pass and optional comment. Bind picks to the exact draft hash and product/source context. Retain explicit feedback separately from inferred rules; an isolated pick is evidence, not blanket approval of every visual property.
5. Generate only after account/API pricing and enforceable budget accounting are ready. Paid generation currently disabled. At most two initial still directions; no automatic paid retry. Seedance is the selected video provider; no purchase by the automation.
6. Add exact logo and necessary factual Vietnamese labels as deterministic layers. No engagement questions, conversation prompts or caption calls to action in images or story videos, even if the schedule requests a question card. These belong to the person writing the post caption. Exact branding, authentic bottle labels and verified scent-note labels remain allowed. No discounts, price claims or promotional scarcity without current confirmation.
7. Show candidates next to the original bottle and source screenshot. Gather image/video feedback separately from each reviewed draft; use it to refine subsequent briefs. Require final human review for identity, aesthetic quality, typography, motion stability and loop quality where applicable.
8. Final approval binds source/creative revision, exact file hashes and a destination. Server validates required file availability, image ratios and video duration/aspect. Recheck actual Drive parent/name/ID and all approval bindings immediately before upload. Changed files/briefs/routes invalidate approval. Upload integration is not yet implemented; no unreviewed uploads or Facebook publishing.

## Staggered Drive delivery

Finish production and collect review approvals as far ahead as the planning buffer allows. Completion or approval does not trigger immediate upload. Keep finished files in the private local queue, then release one posting-day batch at a time into its existing verified day folder. Do not upload the whole future week at once.

Quentin confirmed on 27 September that **Drive uploads must arrive at least seven days before posting**, while staying staggered day by day with randomized timing. This corrects the earlier one-day delivery assumption. Generation and review must finish early enough for that delivery buffer.

Target one saved random time in the default **09:00–11:00 Asia/Ho_Chi_Minh window seven days before the posting date**. Enforce a full 168-hour minimum before the earliest post in that day's batch: if that window is too late, move it to the previous day before drawing the time. With an unknown exact posting time (for example “morning”), conservatively use the start of the posting day as the cutoff, which moves that window to eight calendar days ahead. The daily batch contains that posting date’s eligible approved perfume sets, including story videos. The 09:00–11:00 window is an assistant-selected adjustable default; the minimum seven-day lead is the user's requirement.

Approval can be collected for all available sets ahead of time and remains valid while exact files, source/creative context and destination remain unchanged. No daily reapproval is needed for unchanged sets. Before each release, re-read the posting date, recompute release eligibility, verify all approval bindings and live destination IDs/parentage/name, and check delivery receipts to avoid duplicate uploads. Unapproved sets stay held. Later dates stay held even if already approved. Never backdate files or report them as newly produced; actual production and delivery timestamps are recorded separately.

A missed release window or already-past posting date is held and flagged for Quentin, not automatically caught up as a multi-day dump. A user-authorized early or bulk release must name the affected date(s); it changes timing only and never bypasses review. The onboarding planning exception is not an automatic delivery exception. Draw one release time per posting-date batch, not per file; persist it locally with its timezone and posting date. Retries, restarts and early approvals reuse that time. A posting-date change invalidates that release assignment and requires rechecking timing and approval context. Never shift a release past its configured window or seven-day delivery deadline to manufacture variation. A missed seven-day cutoff requires a timing exception; approval alone does not waive the buffer.

This is saved policy for the future uploader. Automatic uploads remain disabled and the Drive uploader is not implemented yet; the daily 09:00 preflight may prepare the day’s saved random release time, but cannot execute a later upload by itself. A precise timed worker/wakeup must be implemented before this policy becomes operational. Do not sleep inside the daily preflight until the chosen time, upload early at 09:00, or claim queued uploads happened.

## Budget

The approved generation ceiling is $30 per calendar month, including generation subscriptions. Verify provider/account costs before spending and reserve maximum expected charges, counting failures unless refunded. Never retry an unknown remote job without checking it. Warn at $24; stop at $30. Final costs and provider ledger are not implemented yet; leave paid generation disabled.

Three daily posts imply 21 sets weekly, or 63 required images plus 21 story videos before optional fourth images. Do not promise this whole volume can be freshly generated under $30/month. Existing reusable media and efficient adaptations can reduce generation, but costs must be demonstrated in the pilot.

## Cadence and folders

Daily preflight: 09:00 Asia/Ho_Chi_Minh, reading website decisions and source changes. No comment polling. Website clicks save immediately; work runs on the next scheduled check unless handled interactively. The local page is not an always-on hosted worker.

Friday intake targets Monday ten days later; general rule first Monday at least seven days ahead. Keep unfinished batches active. Explicit onboarding exception for Sep28–Oct4 (onboarding-2026-09-28), expires Oct4, timing only. Future bounded exceptions need Quentin's explicit instruction, never a deadline-driven assumption.

Approved hierarchy: year / MM - Month YYYY / DD-MM-YYYY to DD-MM-YYYY / Weekday DD-MM-YYYY. Crossing weeks belong to Monday's month/year. Legacy folders stay unchanged. Folder route cache exists; reverify before delivery.

## Current implementation

Read-only schedule importer, date policy, verified folder inventory, official source evidence, project memory, interactive local dashboard, persistent decisions/event outbox, source/candidate comparison and exact-file approval records are implemented. No generation provider integration, enforceable cost ledger or Drive uploader yet. Refer to docs/dashboard.md for the automation interface.
