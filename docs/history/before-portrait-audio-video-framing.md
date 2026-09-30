# One landscape source, separately composed exports

27 September 2026 · motion-r4 / generation contract r8.

Quentin requests a normal video ratio reusable for stories and posts, keeping the main information central. Working interpretation: **16:9 landscape master**. The existing 3:4 feed format supplies the working feed crop; this is not a newly verified Meta placement requirement. Stories remain 9:16. Do not change still-image ratios.

| View | Retained landscape width | Horizontal crop boundaries |
|---|---:|---|
| Landscape master 16:9 | 100% | 0–100% |
| Feed working crop 3:4 | 42.1875% | 28.90625–71.09375% |
| Optional square 1:1 | 56.25% | 21.875–78.125% |
| Story 9:16 | 31.640625% | 34.1796875–65.8203125% |

These are centred, full-height crop calculations, not platform UI safe areas. Round actual crop rectangles to codec-compatible pixel dimensions at export. Keep the **entire bottle, cap, readable label and essential action within x 37–63%** as a working margin inside the vertical crop. Leave space above/below for breathing room and ending identity. Platform UI overlays and typography require a second check in each export.

The outer landscape can show context, but must not contain a gesture, ingredient reveal or character essential to understanding the story. An entering hand or camera move must work inside the shared frame for the entire action. Do not solve a failed composition with tracking crops, stretching or added blurry sidebars by default. Wide establishing shots may need a different edit if their meaning disappears in portrait; flag this before generating them.

Keep the master free of added editing text and store logo. After cropping, lay out exact perfume name, perfume brand and supplied Belle House logo for each aspect ratio. Preserve authentic bottle labels. Hold the identity within the existing total runtime: around 1.6 seconds in a four-second short, 2–3 seconds in a feature. Never crop a pre-baked landscape title and hope it remains legible.

## Native detail and budget

A 1280×720 master yields roughly **405×720** pixels for the portrait crop; a 1920×1080 master yields roughly **608×1080**. Exact encoding dimensions may need even-pixel rounding. Exporting at 1440×2560 does not recreate lost detail. A larger source or separate portrait generation could improve detail but must be costed and explicitly fit the existing budget; neither is automatically enabled. Check the actual provider dimensions, duration and account billing before submission. No provider capability or price was verified by this geometry change.

## Review and execution

Use docs/video-review-method.md for the complete generated clip. Inspect opening, essential motion, transitions, bottle readability and ending in **each intended crop**, not just the landscape playback. Record native master and crop dimensions, export dimensions, hashes and source/assessment revisions. Each deliverable needs its own exact-file review; a master pick does not approve its crops. Historical assets and votes retain their original bindings.

This is implemented as brief/configuration guidance and a read-only website crop diagram. Local batch cropping is now implemented by scripts/export_media.py; an always-on generation/export worker is not implemented. Current delivery validation still expects the portrait story asset; feed-video delivery requires its own manifest and validation support before use. Paid generation and unattended uploads remain disabled.


### Full-frame video correction — 27 September 2026
Quentin rejects small inset footage on a coloured canvas in every video format. Video must fill the entire canvas throughout, including the ending. Crop the moving master to each ratio; add only transparent typography and the exact store logo over the continuing footage. No inset photograph, opaque end card, letterboxing, padding or frozen card. If a crop loses essential content, stop and flag reframing instead of silently containing it. `scripts/export_media.py` now enforces crop-only video plans and rejects mostly opaque overlays. This correction does not replace scent-card image layouts.


### Shared identity ending — latest 27 September 2026 clarification
Quentin now requests one scripted ending for all videos: full-frame moving footage transitions to a standalone solid-colour identity screen (no inset bottle/photo). Perfume name is centred at x50%/y50%; perfume brand is a separate smaller line above; exact Belle House logo is centred below. The current default is a 0.25s dissolve into the card, with 1.6s total ending inside a short clip (1.35s fully visible hold). These timings and the warm neutral colour are implementation defaults to review, not an already approved visual style. Use fragrance-appropriate card colour with readable type, while retaining positions/transition. Do not duplicate perfume-name text over a bottle shot. If deliberately choosing a bottle-only payoff instead of the shared card, use its authentic label without a repeated name overlay. Default upcoming drafts use the shared identity ending.
This explicitly supersedes the earlier prohibition on a standalone colour card, **not** the prohibition on inset/padded footage. Moving scenes always fill their crop. `export_media.py` produces clean full-frame crops; `compose_video_ending.py` separately fades into the full-canvas graphic. Never shrink or paste the video into that graphic. Keep total duration and billable generated seconds separate; no extra model call for this ending.


### Logo colour adaptation — 27 September 2026
Quentin explicitly permits recolouring the supplied Belle House logo to suit the background, including white on dark footage. Exact logo means its original geometry, lettering, proportions and alpha silhouette; it does not require the original ink colour. Preserve the master JPG. Recolour its derived mask deterministically after cropping, with no AI redraw or generation cost. Prefer black/dark ink on light scenes and white/light ink on dark scenes; a palette colour is allowed if clearly readable. Use a stable colour per shot, and inspect its contrast throughout moving footage and every export (including the transition); do not choose from one frame alone or animate colour changes to chase every frame. Recoloured outputs are new file versions requiring normal review.
The identity-card compositor automatically selects black or white against its solid background; `--logo-color '#RRGGBB'` permits a palette override with a 4.5:1 implementation contrast floor. Typography also switches to readable ink on dark cards. This solid-background check does not certify contrast over live footage. Receipts record the original logo hash, chosen colour and card contrast. Existing reviewed files remain unchanged.


### Transparent monochrome logo correction — latest 27 September 2026
The logo must be pure black or pure white, matching the ending text. Palette-coloured ink is no longer allowed. Use `assets/brand/belle-house-logo-black-transparent.png` or `assets/brand/belle-house-logo-white-transparent.png`, derived deterministically from the supplied master. Preserve the master JPG as provenance. Transparent pixels must remain fully transparent, including gaps between strokes and lettering: never paste a sampled-colour rectangle behind the mark. JPEG paper residue must not become low-opacity haze. Antialiasing belongs in alpha only; visible RGB ink remains pure black/white. The shared logo loader preserves an existing PNG alpha channel; the video ending renders name, brand and logo in the same chosen monochrome ink. No AI redraw. This supersedes the prior permission for palette-coloured logo ink; no existing asset is silently approved or overwritten.


### Native video quality and generative label fidelity — 27 September 2026
Quentin rejects further 480p paid tests and a universal scripted label-replacement approach. Use at least 720p for future generation after mode/access/cost checks. Keep the bottle generative for changing light, human handling and movement; compositing is an optional repair, not the default motion constraint. Original high-quality bottle photos and a separate authentic label close-up should guide the same exact variant. Spell out verified label wording and preserve its layout, font shapes, spacing and bottle curvature. Do not claim a prompt guarantees exact letters. Provide a deliberate readable product hold: enough bottle pixels, label facing camera, in focus, without a hand or glare hiding it. Natural occlusion elsewhere is allowed; reject invented or mutating lettering. Full temporal QA still applies, at native crop resolution.
Seedance 2.0 ModelArk documentation currently lists 720p, 1080p and 4K modes, plus first-frame and multiple image-reference controls. Model/mode restrictions and account/prepaid coverage must be verified before choosing a higher tier; generic capability tables are not evidence that our exact reference request works. No test POST solely to discover support. Sources checked: https://docs.byteplus.com/zh-CN/docs/modelark/2298881 and https://docs.byteplus.com/fr/docs/ModelArk/1520757 and https://docs.byteplus.com/pt/docs/ModelArk/2291680 .
`scripts/export_media.py` now caps every video output to its actual cropped pixels (even dimensions, exact target ratio), retaining full-frame crops and recording both requested and actual sizes. It rejects previously prepared upscaling plans at render time. Compose typography/logo at that actual output size. Image output settings are unchanged. Upscaling does not create detail; no automatic sharpening/AI upscaler can validate invented text. Examples with the current exact-ratio alignment: 1280×720 landscape yields a 396×704 story crop; 1920×1080 yields 594×1056. Native 720×1280 portrait retains far more story detail. Native portrait is recommended for story-first work, but the earlier landscape-master instruction has not silently been replaced; choose the main delivery orientation before the next paid request. Existing files and historical prompts remain unchanged.
The first 480p pilot is archived evidence. Its narrow submit path now rejects new 480p requests. HD submission/reservations still require implementation and verification; do not describe HD production as enabled.
