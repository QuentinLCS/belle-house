## Centered full-frame crops may trim peripheral props — latest 27 September 2026

Quentin explicitly prioritizes the correct ratio, no bars and a centered bottle over retaining every decorative edge. Hero/studio photographic exports may crop peripheral flowers, cloth, scenery and other props. Keep the bottle whole and horizontally centered; never shift it toward a prop, pad the frame, stretch the image, or regenerate merely to retain a decorative edge. This supersedes the earlier requirement to preserve the entire scent arrangement in every photographic crop. Scent-list cards still reflow all factual labels and notes; do not crop text. Celebrity/editorial compositions keep their own intentional layout.

The photo compositor defaults to `allow_peripheral_crop: true` with measured `subject_box`. The shared exporter centers and protects the bottle, records the original arrangement bounds and whether they were trimmed, and rechecks full-frame geometry at render/delivery. A direct photo-export spec must opt in to this policy. `protected_box` remains strict otherwise; video action bounds are not relaxed. Only a crop that cuts the bottle or cannot center it needs a different source. Inspect the actual frame before delivery.

## Bottle-centered photo crops — latest 27 September 2026

For hero and scent-studio photos, measure the bottle bounds in the clean source and supply `subject_box` separately from `protected_box` for the full required arrangement. Center the bottle horizontally at 50%, within 1% of crop width; never shift the crop toward a flower/prop to make the arrangement fit. Keep the full bottle inside the crop. The shared compositor requires the inspected subject bounds, and the exporter checks centering and containment again when rendering. Bounds are measured evidence, not automatic object detection. Celebrity/editorial and scent-card layouts retain their intentional role-specific compositions.

If the centered crop cannot include the protected content, stop and prepare a genuinely portrait composition or a properly extended scene. Do not shrink the protected bounds merely to pass validation; do not add bars, distort, or substitute a shifted crop. Extra source pixels improve detail but do not fix an incompatible aspect ratio. Compose narrow-format masters with a centered bottle and scent elements that fit the intended frame, then inspect all crops before delivery. Preserve historical masters and receipts.

## Full-frame photographic exports — latest 27 September 2026

Photographic images and moving video must fill every export edge to edge. Never use contain, safe-frame, letterboxing, pillarboxing, a blurred filler, or black/white/coloured bars to preserve a wide source in a narrow ratio. Use an inspected crop preserving the bottle and essential content; when that cannot fit, stop and reframe or create a dedicated source. Do not stretch. Scent cards remain intentionally re-laid-out graphic compositions, not padded finished cards. This supersedes earlier image-padding fallbacks.

The shared exporter rejects unsafe auto crops and padding modes, checks saved plans again at render time, and renders crops directly without a padding canvas. Delivery rejects layout-review warnings and padded geometry in matching export receipts. The Bois d’Argent pink studio story was corrected from its clean master with no model call; original files and upload receipts remain historical evidence. New derivative bytes require fresh delivery approval, while unchanged primary picks remain valid.

## Celebrity baseline and image-dependent contrast — 27 September 2026 r6

Align the visible bottom of the transparent bottle to the visible bottom of the Belle House logo in every format. The shared compositor derives bottle y from the logo alpha bounds; transparent margins must not affect alignment. Keep the names/logo group on the left and bottle on the right. Use a stronger smooth black gradient with white text/logo for dark portraits, or white gradient with black text/logo for light portraits, chosen for each image and visually checked. The current OUT portrait is a user-requested private preview only: reuse permission and a high-resolution original remain pending. This supersedes the earlier event-photo preview statements, not source or approval gates.

## Stable celebrity layout and portrait selection — latest 27 September 2026

Quentin found the square/landscape rearrangements messy and the event portrait unsuitable. Preserve one visual order across all five ratios: left-aligned person name, perfume, perfume brand, then the supplied logo as one group; separate alpha bottle on the right. Change size/spacing within these positions rather than swapping sides or scattering elements. The template r4 implements this proposal with smooth lower photographic shading and no coloured panels. Evaluate real crops, face/label visibility and group spacing together in a contact sheet; no finished-layout cropping.

Select the portrait before final card composition: authentic, clean lighting, recognizable face, quiet background, useful headroom and body/negative space, sufficient native detail, and recorded reuse terms. Reject busy event snapshots, very tight headshots that cannot support the five layouts, or a nominally large file with poor photographic detail. A copyrighted professional portrait may be shown as an inspiration candidate; do not treat its visual quality, a Like or its public URL as reuse permission. The current Pierre Niney event photo remains provisional for layout studies. A sharper 2010 CC portrait was inspected and rejected for crop fit; an OUT / Steeve Beckouet editorial portrait is a reference candidate with rights unconfirmed. Do not claim a replacement was selected.

## All celebrity formats and readable branding — latest 27 September 2026

Celebrity cards must use the same five image profiles as the rest of the set: 1:1, 3:4, 4:5, 9:16 and 16:9. Run `scripts/compose_image_set.py` with `kind: celebrity`; it prepares transparent per-format overlays and calls `scripts/export_media.py` with crop-only portrait framing. Use `templates/celebrity-card-layout.json` as the starting layout, then inspect each real portrait. Protect the face in the photographic crop and reposition the separate alpha bottle, names and exact logo for each canvas. Never crop a finished text-bearing card. No padding or coloured text panels; no new model call for alternate formats.

Quentin requested a reference-like dark gradient for readable text and rejected the bottom-right logo placement. Place the white logo above the left-aligned name block on a sufficiently dark region, inset from edges. Use a smooth transparent lower gradient; keep the real photo visible and the face uncovered. The current gradient and layout are reviewable implementation choices, not approval. Existing originals and decisions remain historical; new files need their own review. Five variants are exposed together in the existing website format buttons.

# Portrait-first video with sound — current contract, 27 September 2026

This overrides all earlier landscape-video and silent-video instructions. Every new video uses a clean 9:16 portrait master at minimum 720p, with sound. Generate the original bottle and real scene interaction together; authentic full-bottle and close-up references plus exact verified label wording guide fidelity but cannot guarantee unchanged letters. Review native frames and sound before finalization. Do not submit until exact resolution/mode/audio pricing, prepaid coverage and durable reservations are verified. No automatic paid retries, 480p tests or upscaling.

Story is the primary composition. Derive 3:4 feed and other useful formats by full-frame cropping at or below native pixels. Preserve bottle prominence in portrait; do not make it tiny simply to support 16:9. A 720×1280 source allows a 720×960 feed crop and 720×720 square only when all essential content survives. Wide output is conditional, not promised: stop/flag unsafe crops, never pad, stretch, or spend on another generation automatically. Per-shot framing can differ. For a centered 3:4 crop, y12.5–87.5% survives; actual reviewed bounds, not aspirational percentages, control export.

Request Seedance synchronized environmental/action sound with `generate_audio: true` and an explicit audio paragraph in each brief. Match the depicted world; no automatic speech, unrelated rain/birds/spraying, or obligatory music. A subtle original/licensed musical ending is optional, not yet selected. Carry sound into the identity card, fade naturally within the runtime, check actual audibility/sync/clipping and artifacts by listening. An audio stream alone is not completed sound QA. Replace weak audio separately using cleared assets if useful; do not regenerate good visuals just for audio. Current audio-capable HD submission is not yet enabled or price-verified.

Still images retain 4:3 landscape masters as the default for the studio composition and reusable scene, provided inspected crops preserve the subject and readable native detail. The 3:4 context hero can use a purpose-composed portrait source if a landscape composition compromises bottle scale; do not force every image through every ratio. Scent cards are re-laid-out per format with complete notes, never blindly cropped. All media can lose detail through cropping; images are not exempt.

Use the shared scripted ending: dissolve into a full-canvas colour card, name centered, perfume brand above, transparent Belle House logo below; logo and ending text use the same pure black or white. No inset footage. Short videos target 4s and stay below 5s; explicit features 10–30s. Review, budget ($20 planned/$10 buffer), source and delivery gates remain unchanged. Existing landscape/silent files retain original provenance and are not silently treated as compliant new versions.

---

# Local image and video export step

Contract r9 · 27 September 2026. Run `scripts/export_media.py` after a source is generated, before crop-specific branding/layout and draft review. Same CLI and presets for images and video; no model/API call and no Google writes. The local workflow must invoke it explicitly; no always-on generation worker is implied.

## Source composition

- Clean photographic stills: working **4:3 landscape** master, highest useful native size available within the current image workflow. Square, 3:4, 4:5, 9:16 and 16:9 are derivatives. Do not force old portrait sources into new fake landscape masters.
- For a 4:3 master, the 9:16 centre crop retains x 28.90625–71.09375%; the 16:9 crop retains y 12.5–87.5%. Keep the entire bottle, cap and essential scent composition within **x 32–68%, y 16–84%** as a working margin inside this common area. Background is expendable; meaningful notes are not. Check the whole composition, not just the label. This is an assistant-chosen practical ratio implementing the user's request for croppable landscape images.
- Videos: clean 16:9 source and existing central motion rule in docs/video-framing.md. Do not constrain a multi-scene film using only its last frame: protected bounds must cover essential content throughout.
- Scent cards: generate the photographic scene separately. Crop its scene, then compose **all sourced notes, cutouts and text separately for each canvas**. The legacy square renderer remains available; scripts/compose_image_set.py now provides responsive full-list layouts for all five export profiles. Never lose notes to make a crop fit. Existing finished cards can be preserved on a plain canvas for review.
- Add exact logo and typography after cropping, per aspect ratio. Clean masters retain genuine bottle labels. A generated 4:3 composition may still fail a particular crop; generation instructions do not guarantee successful framing.

## Presets and execution

`config/export-profiles.json` defines square 1:1, feed 3:4, alternate feed 4:5, story 9:16 and landscape 16:9. All are exported by default, or a spec can request a subset. These are production presets, not claims about current platform requirements. For a multi-image carousel use files from **one ratio family**; square or feed versions may be reordered without mixed dimensions. The recommended hero → studio → notes sequence remains editorial guidance, not a script constraint.

Use the bundled Python with Pillow, plus ffmpeg/ffprobe on PATH:

```sh
python3 scripts/export_media.py data/state/exports/job-r1.json --plan
python3 scripts/export_media.py data/state/exports/job-r1.json
```

Paths in the spec are relative to the spec file. Minimal example:

```json
{
  "output_dir": "../../../outputs/job-r1/exports-r1",
  "context": {"generation_contract_revision": "2026-09-27-r9", "assessment_revision": "CURRENT"},
  "assets": [{
    "id": "hero",
    "source": "../../../outputs/job-r1/hero-clean.png",
    "expected_sha256": "REPLACE_WITH_REAL_HASH",
    "protected_box": [0.32, 0.16, 0.68, 0.84],
    "focal_point": [0.5, 0.5],
    "fit": "auto",
    "background": "#F3F0E9"
  }]
}
```

The box must describe **actual inspected essential content**, not copied aspirational coordinates. Missing bounds protect the entire source. It is not automatic object detection. For video use the union of bounds across the reviewed action. `auto` crops only if the box survives, otherwise contains the complete source on a solid canvas and flags layout review. `crop` stops on unsafe geometry; `contain` always preserves the full source. No stretching, synthetic backgrounds or generative fill. Bounds include all text/logo if the source already has them.

Optional per-profile `overlays` accept an exact-canvas RGBA PNG, for example `"story": {"path":"story-branding.png", "start_seconds":2.4, "end_seconds":4}`. For images the overlay covers the final image; for video it is timed inside the existing runtime. Compose this PNG from the supplied real logo and deterministic typography. The exporter does not generate or invent branding.

## Evidence and limitations

Each new output directory includes `manifest.json`: source/overlay/config/spec hashes, crop box, native source/content dimensions, scaled/export dimensions, upscaling flags, actual output hashes and duration. Originals are unchanged, existing output directories cannot be overwritten, partial failed batches are removed. Each derivative is unapproved and requires review. Never copy source approval to derivatives.

PNG images; H.264 MP4 at 24fps, square pixels, audio preserved when present as AAC. No soundtrack is added. Rotated/non-square-pixel video and animated images require deliberate normalization first. Fractional crop geometry is rounded to exact-ratio even dimensions. Increasing export pixels is not extra native detail. Video export does not choose short versus feature or enforce business duration limits: the existing delivery checks still apply.

Automatic crops and multi-aspect scent-card layouts are implemented; automatic publishing and feed-video delivery validation are not. Never claim a padded card is a finished redesigned layout. Review safe areas, readability and motion at intended viewing size before choosing final files.

## Complete image sets

`scripts/compose_image_set.py SPEC` runs the shared exporter with aspect-specific original-logo overlays, then lays out all supplied scent tiers/cutouts without omitting notes. Square/wide use a photographic side panel; portrait uses a photograph above the list. Text and icons stay left aligned. Story note text finishes before the bottom 20% and the logo starts below the top 14% guideline. It uses supplied product title/subtitle and layers, not generated wording. Runtime records note IDs, positions and input/output hashes. Overflow raises an error. Do not overwrite existing output folders.

The new optional exporter fit `safe-frame` preserves the planned centre crop plus supplied protected content, with a small margin, then pads only where needed. It avoids shrinking a whole wide photograph onto a narrow canvas. Plain borders remain flagged for review; no invented scenery, blur or model call. Bounds must cover actual content.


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

For source-backed lists longer than nine notes, the scent-card compositor uses four columns in square/portrait and six in wide layouts. Per-format row heights and layer gaps stay identical to sparse cards. Keep all disclosed tiers and descriptors; brands without a disclosed pyramid use a single clearly labelled notes list. Inspect the narrower photo panel and actual complete text bounds in every pairing. This deterministic reflow needs no new model generation.


## Four-photo collage left tile — 29 September 2026
Use `collage-left` (2:3, 1440 × 2160) for the large left photograph and three `square` files on the right. Generate the crop from the clean master, center the bottle, and add the monochrome logo afterward with an inset margin. Never crop an already branded feed image. This is an additional image export, not a video or theme-collection format. Facebook may alter previews across surfaces; inspect the publishing preview.
