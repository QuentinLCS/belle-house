# AGENTS.md consolidation log (1 October 2026)

The consolidated `AGENTS.md` keeps every current rule. The previous file is preserved byte-for-byte in `AGENTS-2026-10-01-original.md`. Below is every change made. Archived sections appear in full in the original file.

## Change log

### Flowing readable payoff — latest clarification 29 September 2026 — edited
Reason: Missing space typo only.
- Before: or1.5-second
- After: or 1.5-second

### Flowing readable payoff — latest clarification 29 September 2026 — edited
Reason: Missing space typo only.
- Before: stay4–8
- After: stay 4–8

### Flowing readable payoff — latest clarification 29 September 2026 — edited
Reason: Missing space typo only.
- Before: and1.5-second
- After: and 1.5-second

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: a4s
- After: a 4s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: with0.8s
- After: with 0.8s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: and2.4s
- After: and 2.4s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: at2.4s
- After: at 2.4s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: by1.2s
- After: by 1.2s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: height35%
- After: height 35%

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: maximum40%
- After: maximum 40%

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: reveal0.6–1.2s
- After: reveal 0.6–1.2s

### Video composition and timing correction — 29 September 2026 — edited
Reason: Missing space typo only.
- Before: about1–1.75s
- After: about 1–1.75s

### Readable product payoff and flexible shorts — latest 29 September 2026 — edited
Reason: Flowing readable payoff (latest clarification) explicitly supersedes camera_settled and the 1.5 s minimum.
- Before: Plan backwards from its dissolve: the final live-action shot must show the authentic front label clearly, unobstructed and facing the camera, with the camera settled and no orbit/rotation/zoom or focus drift, for at least 1.5 continuous seconds BEFORE the outro starts.
- After: Plan backwards from its dissolve: the final live-action shot must show the authentic front label clearly, unobstructed and facing the camera BEFORE the outro starts. The readable window and camera-motion rules are in "Flowing readable payoff" above, which superseded the settled-camera 1.5-second hold.

### Readable product payoff and flexible shorts — latest 29 September 2026 — edited
Reason: r2/camera_settled superseded by Flowing readable payoff; code now enforces r3.
- Before: Use video-shot-contract-r2 with explicit label_facing_camera and camera_settled booleans on the payoff shot; validate before spending.
- After: Use the current structured shot contract (`video-shot-contract-r3`, enforced by scripts/video_request_contract.py: label_facing_camera on the final visible shot and at least 1 s readable before the dissolve); validate before spending.

### Video composition and timing correction — 29 September 2026 — edited
Reason: Contract revision advanced to r3 in code.
- Before: Future video requests must contain `shot_contract.revision: video-shot-contract-r1`
- After: Future video requests must contain the current `shot_contract.revision` (now `video-shot-contract-r3`)

### Video composition and timing correction — 29 September 2026 — edited
Reason: Readable-hold length superseded by Flowing readable payoff / r3 (1 s).
- Before: complete the reveal by 1.2s where possible and reserve at least0.8s continuous visible-product hold before the dissolve.
- After: complete the reveal by 1.2s where possible and reserve the readable final second before the dissolve (Flowing readable payoff; r3 enforces at least 1 s).

### Current story cadence — 27 September 2026 — edited
Reason: "Readable product payoff and flexible shorts" supersedes all under-five-second rules.
- Before: A selected short remains target 4s, under 5s; features require explicit matching format.
- After: A selected short is 4–8 s total including the scripted ending (see Readable product payoff and flexible shorts); features require explicit matching format.

### Longer scripted identity ending — latest 27 September 2026 — edited
Reason: Under-5 s superseded by 4–8 s shorts.
- Before: The final encoded short must still be strictly under 5 seconds; features stay 10–30 seconds.
- After: The final encoded short is 4–8 seconds inclusive (the former under-5-second limit is superseded); features stay 10–30 seconds.

### Portrait-first video with sound — current contract, 27 September 2026 — edited
Reason: Under-5 s superseded by 4–8 s shorts.
- Before: Short videos target 4s and stay below 5s; explicit features 10–30s.
- After: Short videos are 4–8 s total including the ending; explicit features 10–30s.

### Portrait-first video with sound — current contract, 27 September 2026 — edited
Reason: Superseded by Attended HD/audio pilot.
- Before: Current audio-capable HD submission is not yet enabled or price-verified.
- After: Attended audio-capable 720p submission was later implemented (see Attended HD/audio pilot); every request still needs exact-mode pricing evidence.

### Belle House production rules — edited
Reason: Superseded by Current story cadence (one video per day) and 4–8 s shorts.
- Before: plus (5) required 9:16 story video **strictly under 5 seconds**, matching the hero theme. Target 4 seconds.
- After: plus (5) a 9:16 story matching the hero theme: new video for at most one perfume per posting day (4–8 s total; see Current story cadence and Readable product payoff), otherwise a reviewed still story.

### Belle House production rules — edited
Reason: Under-5 s superseded by 4–8 s shorts.
- Before: short videos remain target 4s and strictly under 5s.
- After: short videos are 4–8 s total (see Readable product payoff and flexible shorts).

### Belle House production rules — edited
Reason: Four-second target superseded by 4–8 s shorts.
- Before: Story remains 9:16, target four seconds, extending the context hero.
- After: Story remains 9:16, extending the context hero; duration follows the current video rules.

### Attended HD/audio pilot — latest 27 September 2026 — edited
Reason: Code (seedance.reservation_for) now supports 4–7 s and 12 s.
- Before: supports exactly Seedance 2.0, four seconds, 720p, 9:16,
- After: supports exactly Seedance 2.0, 4–7 seconds (or an explicit 12-second feature), 720p, 9:16,

### Attended HD/audio pilot — latest 27 September 2026 — edited
Reason: Code reserves $0.25/s.
- Before: One $1 reservation is committed before POST;
- After: A duration-scaled reservation ($0.25 per generated second, e.g. $1 for 4 s) is committed before POST;

### Native video quality and generative label fidelity — 27 September 2026 — edited
Reason: Orientation decision resolved by Portrait-first video with sound.
- Before: Native portrait is recommended for story-first work, but the earlier landscape-master instruction has not silently been replaced; choose the main delivery orientation before the next paid request.
- After: Native portrait was subsequently chosen as the video master (Portrait-first video with sound).

### Native video quality and generative label fidelity — 27 September 2026 — edited
Reason: Superseded by Attended HD/audio pilot.
- Before: HD submission/reservations still require implementation and verification; do not describe HD production as enabled.
- After: Attended 720p/audio submission with durable reservations was since implemented (Attended HD/audio pilot).

### Belle House production rules — edited
Reason: Budget split per Current story cadence; attended submitter exists; master switch now enforced in code (1 Oct review fix).
- Before: Monthly pilot generation budget: USD 30. Paid generation disabled pending provider cost/access verification and enforceable cost accounting. No subscriptions/purchases authorized.
- After: Monthly generation cap: USD 30, used as $20 planned production plus a $10 protected buffer. Paid generation runs only as attended one-shot requests (exact-plan `pilot_video_authorization`) and only while the master switch `paid_generation_enabled` in config/workflow.json is true; Quentin owns that switch and turning it off stops every paid submission. No subscriptions/purchases authorized.

### Belle House production rules — edited
Reason: Superseded by Automatic acceptance after QA.
- Before: optionally comment on either, and approve the finished set for delivery.
- After: optionally comment on either; manual delivery approval remains available, but automatic acceptance after QA is the current mode.

### Belle House production rules — edited
Reason: Manual-only approval superseded by Automatic acceptance after QA (Quentin: "no need to approve").
- Before: User reviews finished images/videos before Drive upload. Approval binds exact file hashes, source/creative revision and destination; changed inputs invalidate it. Never auto-approve or equate technical QA/deadlines with human approval.
- After: Approval (a human pick/approval, or policy acceptance under Automatic acceptance after QA) binds exact file hashes, source/creative revision and destination; changed inputs invalidate it. Never record policy acceptance as a human vote.

### Belle House production rules — edited
Reason: Superseded by Automatic uploads without AI.
- Before: This policy does not enable the pending uploader.
- After: The desktop worker (Automatic uploads without AI) enforces this timing.

### Belle House production rules — edited
Reason: Superseded by Facebook Posts and year-first months.
- Before: Approved hierarchy is year / month including year / full Monday–Sunday week / weekday DD-MM-YYYY, with crossing weeks under Monday's month/year.
- After: Approved hierarchy: see Facebook Posts and year-first months (Facebook Posts / YYYY-MM - Month YYYY / week / NN - day / NN - slot perfume folder), with crossing weeks under Monday's month/year.

### Belle House production rules — edited
Reason: Connector delivery superseded by the desktop worker.
- Before: Google source/delivery operations use connectors/APIs.
- After: Google source reads use connectors/APIs; deliverables go only through the desktop worker (Automatic uploads without AI).

### Later user override: opt-out automation (27 September 2026) — edited
Reason: Superseded by Automatic acceptance after QA.
- Before: Manual review remains active now.
- After: Current state: automatic acceptance after QA is active (see Automatic acceptance after QA).

### Later user override: opt-out automation (27 September 2026) — edited
Reason: Superseded by Automatic uploads without AI and Automatic acceptance after QA.
- Before: The website switch and policy evaluator exist; production/delivery workers remain unconnected and the switch must remain OFF until workflow approval and worker verification.
- After: The desktop delivery worker is connected (Automatic uploads without AI); production generation remains attended.

### Picked files flow directly to delivery — latest 27 September 2026 — edited
Reason: Superseded by Automatic acceptance after QA.
- Before: Approval remains an explicit user action.
- After: Manual approval remains available; automatic acceptance after QA is the current mode.

### Picked files flow directly to delivery — latest 27 September 2026 — edited
Reason: Superseded by Automatic uploads without AI.
- Before: No upload worker is enabled.
- After: Release is performed by the desktop worker.

### Drive delivery integration — latest 27 September 2026 — moved to history (fully superseded)
Reason: Connector upload protocol superseded by the desktop worker ("Automatic uploads without AI": do not use the old connector write path alongside this worker). Principles it shared (in-place replacement, no uncertain retries) are restated there.

### Delivered revision updates — latest 27 September 2026 — moved to history (fully superseded)
Reason: drive_delivery.py `next` connector path superseded by the desktop worker, which replaces the same file ID in place.

### Original folder naming restored — latest user correction, 27 September 2026 — moved to history (fully superseded)
Reason: Weekday/padded-date names superseded by NN-prefixed names (Chronological folder names) and Facebook Posts year-first months; its surviving points (keep IDs, Monday-owned month) are restated there.

### Chronological folder names — latest 28 September 2026 — edited
Reason: Year/month levels superseded by Facebook Posts and year-first months.
- Before: Year (`2026`), padded month (`09 - September 2026`) and week (`28-09-2026 to 04-10-2026`) names already sort correctly within their parents and stay unchanged.
- After: Week names (`28-09-2026 to 04-10-2026`) already sort correctly; the year and month levels now follow "Facebook Posts and year-first months".

### Per-perfume delivery folders — latest 28 September 2026 — edited
Reason: Unprefixed names superseded by Chronological folder names.
- Before: Every day folder contains one folder per scheduled perfume/slot: `Morning - Resolved perfume name - DD-MM-YYYY`, `Midday - ...`, or `Evening - ...`.
- After: Every day folder contains one folder per scheduled perfume/slot, named `NN - Slot - Resolved perfume name - DD-MM-YYYY` (numeric prefix per Chronological folder names).

### Per-perfume delivery folders — latest 28 September 2026 — edited
Reason: Superseded by Facebook Posts and year-first months.
- Before: Year/month/week/day conventions stay unchanged.
- After: Year/month/week/day conventions follow Facebook Posts and year-first months.

### Theme collection delivery folders — 28 September 2026 — edited
Reason: Folder renamed to Facebook Posts.
- Before: a sibling of `2026` and `Celebrities`
- After: a sibling of `Facebook Posts` (the former `2026` folder, same Drive ID) and `Celebrities`

### Theme collection delivery folders — 28 September 2026 — edited
Reason: Superseded by Question folders for real theme collections.
- Before: Real finished posts are flat in this base folder, named with date, theme, plan ID and format; do not create per-theme or per-week subfolders.
- After: Real finished posts go in question folders (see Question folders for real theme collections, which superseded the former flat layout); do not create per-theme or per-week subfolders.

### Reusable flat perfume-bottle library — latest 28 September 2026 — edited
Reason: Folder renamed to Facebook Posts.
- Before: beside `2026`, `Celebrities`
- After: beside `Facebook Posts` (former `2026`), `Celebrities`

### Reusable flat perfume-bottle library — latest 28 September 2026 — edited
Reason: Default collection size is six (Default six-perfume collections).
- Before: No eight-perfume production post until eight distinct suitable perfumes share a supported category;
- After: No production collection until enough distinct suitable perfumes (six for the default split layout, eight for the optional ring) share a supported category;

### Authentic perfume-brand logos — latest 28 September 2026 — edited
Reason: Folder renamed to Facebook Posts.
- Before: `Theme Collections` and `2026`
- After: `Theme Collections` and `Facebook Posts` (former `2026`)

### Scent categories and weekly roundups — 28 September 2026 — edited
Reason: Folder renamed to Facebook Posts.
- Before: beside 2026 and Celebrities
- After: beside Facebook Posts (former 2026) and Celebrities

### Eight-perfume category moodboards — 28 September 2026, latest — scope note added
Reason: Default six-perfume collections supersedes universal eight-bottle rules; ring remains available.
- Added: since 29 September the default real collection is the six-perfume artwork-left split layout (Default six-perfume collections). The rules in this section govern the optional eight-perfume ring (`render_ring` / `layout: ring`), whose centre is now one original artwork (Original sign and element artwork) or, where still used, the four-photo mood block.

### Scent categories and weekly roundups — 28 September 2026 — scope note added
Reason: Default six-perfume collections supersedes universal eight-bottle rules.
- Added: collections now default to six perfumes (Default six-perfume collections); "eight" below applies to the optional ring layout.

### Original sign and element artwork — latest 28 September 2026 — edited
Reason: Default six-perfume collections.
- Before: Use one artwork centre with the existing eight-bottle square, contrasting theme band and gradient.
- After: Use one artwork centre with the existing eight-bottle square, contrasting theme band and gradient (the default real layout is now the six-perfume split with the artwork on the left).

### Collection typography, gradients and sign artwork — latest 28 September 2026 — edited
Reason: Resolved by Original sign and element artwork.
- Before: Seek richer sourced illustrations or 3D artwork in a coherent family;
- After: Seek richer artwork in a coherent family (resolved by Original sign and element artwork);

### Mobile typography and separate theme heading — 28 September 2026 — edited
Reason: Later element-specific size.
- Before: top heading 42 px
- After: top heading 42 px (element collections later enlarged the shared question to 62 px; see Full-sheet element collections)

### Shared identity ending — latest 27 September 2026 clarification — edited
Reason: Superseded by Longer scripted identity ending.
- Before: The current default is a 0.25s dissolve into the card, with 1.6s total ending inside a short clip (1.35s fully visible hold). These timings and the warm neutral colour are implementation defaults to review, not an already approved visual style.
- After: Timing is now 2.4 s (short) / 3.3 s (feature) including the 0.25 s dissolve (see Longer scripted identity ending).

### Shared identity ending — latest 27 September 2026 clarification — edited
Reason: Superseded by Authentic perfume-brand logos and Equal visual gaps.
- Before: perfume brand is a separate smaller line above;
- After: perfume brand is a separate smaller element above (now the authentic brand logo, positioned per Equal visual gaps);

### Full-frame video correction — 27 September 2026 — edited
Reason: Opaque card prohibition explicitly superseded by Shared identity ending.
- Before: No inset photograph, opaque end card, letterboxing, padding or frozen card.
- After: No inset photograph, letterboxing, padding or frozen footage frame (the standalone identity card was later allowed; see Shared identity ending).

### Logo colour adaptation — 27 September 2026 — moved to history (fully superseded)
Reason: Palette-coloured ink superseded by Transparent monochrome logo correction. Its surviving principles (exact geometry/alpha, master JPG provenance, deterministic masks, one stable ink per shot, contrast inspection across footage/transition/exports, automatic black/white selection, new-version review, and receipts recording logo hash, chosen colour and card contrast) were merged into that section.

### Transparent monochrome logo correction — latest 27 September 2026 — edited
Reason: Merged surviving principles from archived Logo colour adaptation.
- Before: No AI redraw. This supersedes the prior permission for palette-coloured logo ink; no existing asset is silently approved or overwritten.
- After: No AI redraw. Exact logo means the original geometry, lettering, proportions and alpha silhouette; preserve the master JPG and derive masks deterministically. Choose one stable ink per shot and inspect contrast through moving footage, the transition and every export; never animate colour changes to chase frames. The identity-card compositor selects black or white against its solid background and switches the typography with it; that check does not certify contrast over live footage. Recoloured outputs are new file versions requiring normal review. Receipts record the original logo hash, chosen colour and card contrast. This supersedes the prior permission for palette-coloured logo ink; no existing asset is silently approved or overwritten.

### Latest clarification: one master, scripted formats — edited
Reason: Equal visual gaps supersedes keeping the former brand-logo position.
- Before: Video-ending exception: preserve the existing brand/name/subtitle/logo positions, spacing, hold and transition timings.
- After: Video-ending exception: preserve the existing brand/name/subtitle/logo positions, spacing, hold and transition timings (the brand-logo position was later adjusted by Equal visual gaps).

### Landscape source and central crops — 2026-09-27-r8 — moved to history (fully superseded)
Reason: Landscape 16:9 video master superseded by Portrait-first video with sound ("overrides all earlier landscape-video ... instructions").

### Shared export step and image masters — 2026-09-27-r9 — edited
Reason: Superseded by Portrait-first video with sound.
- Before: Video source remains 16:9.
- After: Video source is now the 9:16 portrait master (Portrait-first video with sound).

### Shared export step and image masters — 2026-09-27-r9 — edited
Reason: Superseded by the "Current implementation update" paragraph (responsive scent-card layouts exist).
- Before: Existing square card renderer has no multi-aspect reflow; preserve full old cards on a solid canvas and flag layout review when cropping would remove content. 
- After: (removed)

### Celebrity editorial cards — 27 September 2026 — scope note added
Reason: Latest user override makes usage checks advisory.
- Added: usage-evidence and portrait-permission checks are advisory (Celebrity usage checks are advisory); portrait quality and portrait_fit remain mandatory.

### Belle House production rules — edited
Reason: Document has advanced to r9.
- Before: Current generation input contract: docs/generation-inputs.md (2026-09-27-r6).
- After: Current generation input contract: docs/generation-inputs.md (2026-09-27-r9 at consolidation; always use the file's current revision).

### Belle House production rules — edited
Reason: Document has advanced to r9.
- Before: Current input contract is docs/generation-inputs.md (2026-09-27-r7).
- After: Current input contract: docs/generation-inputs.md (use its current revision).

### Automatic uploads without AI — latest 28 September 2026 — edited
Reason: 1 Oct review fix: master switch enforced; grant scope validated in code.
- Before: Do not use the old connector write path alongside this worker.
- After: Do not use the old connector write path alongside this worker. The master switch `automatic_upload_enabled` (checked before every write, including libraries) and `desktop_delivery.enabled` must both be true; the dashboard shows them. Timing exceptions in `desktop_delivery.immediate_exceptions` need a `basis` quoting Quentin's instruction, a timezone-aware `expires_at` and an explicit `scope`: `exact_signatures` for exact reviewed corrections, `all_revisions` only when the instruction covers later revisions. Never invent or renew one.

