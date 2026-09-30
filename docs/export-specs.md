## Centered full-frame crops may trim peripheral props — latest 27 September 2026

Quentin explicitly prioritizes the correct ratio, no bars and a centered bottle over retaining every decorative edge. Hero/studio photographic exports may crop peripheral flowers, cloth, scenery and other props. Keep the bottle whole and horizontally centered; never shift it toward a prop, pad the frame, stretch the image, or regenerate merely to retain a decorative edge. This supersedes the earlier requirement to preserve the entire scent arrangement in every photographic crop. Scent-list cards still reflow all factual labels and notes; do not crop text. Celebrity/editorial compositions keep their own intentional layout.

The photo compositor defaults to `allow_peripheral_crop: true` with measured `subject_box`. The shared exporter centers and protects the bottle, records the original arrangement bounds and whether they were trimmed, and rechecks full-frame geometry at render/delivery. A direct photo-export spec must opt in to this policy. `protected_box` remains strict otherwise; video action bounds are not relaxed. Only a crop that cuts the bottle or cannot center it needs a different source. Inspect the actual frame before delivery.

## Full-frame photographic exports — latest 27 September 2026

Photographic images and moving video must fill every export edge to edge. Never use contain, safe-frame, letterboxing, pillarboxing, a blurred filler, or black/white/coloured bars to preserve a wide source in a narrow ratio. Use an inspected crop preserving the bottle and essential content; when that cannot fit, stop and reframe or create a dedicated source. Do not stretch. Scent cards remain intentionally re-laid-out graphic compositions, not padded finished cards. This supersedes earlier image-padding fallbacks.

The shared exporter rejects unsafe auto crops and padding modes, checks saved plans again at render time, and renders crops directly without a padding canvas. Delivery rejects layout-review warnings and padded geometry in matching export receipts. The Bois d’Argent pink studio story was corrected from its clean master with no model call; original files and upload receipts remain historical evidence. New derivative bytes require fresh delivery approval, while unchanged primary picks remain valid.

# Current requested exports — 27 September 2026

| Role | Ratio | Target export | Format |
|---|---|---|---|
| Context hero | 3:4 | 1440 × 1920 | PNG |
| Studio scent composition | 1:1 | 1440 × 1440 | PNG |
| Matching text/image scent list | 1:1 | 1440 × 1440 | PNG |
| Optional permitted existing extra | Default 1:1 | 1440 × 1440 | PNG/JPG |
| Required story video | 9:16 | 1440 × 2560 | MP4, H.264, progressive, square pixels, fixed frame rate; target 4 seconds, strictly below 5 |

These user-requested masters override old 4:5 feed and 5–8-second suggestions. Native and export resolution are separate fields; resizing does not create native detail. Current hero drafts are 1086 × 1448, not native 1440 × 1920. Record actual provider resolution and full generated duration/cost, even when trimming a longer clip.

Source placement guidance was inspected on 27 September 2026. Mixed-aspect organic sets are not automatically valid for every boosted carousel or ad placement; check the intended placement before producing derivatives. Do not silently change the requested masters. Legacy source guidance is retained only in docs/history/export-specs-before-role-alignment-2026-09-27.md.

Use percentage-based safe areas and inspect the placement preview. The previously inspected Story video guide reserved roughly 14% top and 20% bottom from key text/logo; keep labels unobstructed. Optional audio must be cleared; use AAC when included. Preserve legible deterministic Vietnamese type and original supplied logo.

Source pages: https://www.facebook.com/business/ads-guide/update/image/facebook-feed , https://www.facebook.com/business/ads-guide/update/image/facebook-story , https://www.facebook.com/business/ads-guide/update/video/facebook-story . This cleanup is not a new verification of Meta's current placement rules.

## Feature video addition — 27 September 2026

Explicitly planned features: 9:16, 1440×2560 target export, MP4/H.264, 10–30s inclusive. Default short remains 4s and under 5s. Native resolution is recorded separately. Manifest motion_brief.format and asset.video_format must both be feature; a long clip without matching metadata fails delivery readiness. All videos finish with deterministic perfume name, perfume brand and supplied store logo. End hold is included in runtime, not appended beyond the limit.

## Landscape source and central crops — 2026-09-27-r8

Latest video framing: use a clean **16:9 landscape generation master**, with the full bottle and essential action central throughout. The **9:16 story is an export**, not the source generation ratio. A 3:4 feed crop is the working companion to the existing hero format; verify intended placement before delivery. Keep required action within x 37–63% of the wide frame, inside the story crop x 34.18–65.82%. Scenery outside can be decorative but must not carry essential meaning. Recompose perfume name, perfume brand and exact store logo after each crop. Check start/action/transitions/end and crop-native detail, not just the landscape final frame. See docs/video-framing.md. No automatic higher-resolution spending, crop worker or feed-delivery validation is enabled by this policy. Duration rules, budget and approval gates remain unchanged; historical assets retain original bindings.

## Shared export step and image masters — 2026-09-27-r9

Quentin requests scripts to derive all needed image/video formats after generation. Use `scripts/export_media.py` and `config/export-profiles.json` per `docs/media-exports.md` after each new clean master, then compose branding/text for each export. Working still source: **4:3 landscape**, with complete bottle/essential scent arrangement inside x 32–68%, y 16–84%; deliverable ratios stay unchanged. Video source remains 16:9. Avoid generating added text/logo into masters. Scent-card photo backgrounds can be cropped, but the complete note layout must be composed per format, not blindly cropped. Existing square card renderer has no multi-aspect reflow; preserve full old cards on a solid canvas and flag layout review when cropping would remove content. The export script handles both images/videos, records hashes/native detail and never transfers approval. No model call, upload or automatic spending. This supersedes earlier statements that no local crop script exists; no always-on worker is enabled.

## Distinct scent photographs, collage exports and readable files — 28 September 2026

The scent card now has its own freshly generated photograph: same palette/lighting family as the scent studio, different composition. Do not reuse the hero or studio photograph. Bind `notes_source`, its hash and both `paired_photo_sources`; the compositor rejects reused pixels. Also export the third photograph as a standalone additional image in every supported format, alongside the complete reflowed scent card. Keep sourced sensory descriptions and all note labels.

Add `collage-wide` (2:1) for the supplied Facebook wide top tile; use `square` (1:1) for bottom tiles. This is a placement option, not a guarantee of Facebook's collage algorithm. Keep core formats. Frame the single landscape master to support every intended crop; hold an incompatible source rather than generating a separate image for each format. Never pad or cut the bottle. Existing celebrity/video families retain their separately reviewed safe formats.

Delivery names use role and format: `01-context-feed.png`, `02-scent-studio-collage-wide.png`, `03-scent-photo-square.png`, `04-scent-list-square.png`, `05-celebrity-story.png`, `06-video-story.mp4`. Product/date/slot remain in the enclosing perfume folder. Exact hashes belong in receipts. Renames must preserve verified Drive identity, avoid collisions and be recorded; revised bytes replace that same file. Automatic acceptance and the scheduled desktop worker remain responsible for release after current QA, timing and destination checks. No routine manual review is required; integrity verification remains automated.

### Latest clarification: one master, scripted formats
Generate one landscape master per photograph. The distinct third master is shared by its standalone photo family and the scent-card panels. All square, feed, story, landscape and 2:1 outputs come from cropping or card reflow scripts; never make an AI call for each format. Plan source framing for the widest and narrowest intended crops before generation. An incompatible master requires a deliberate source-level correction, not automatic per-format generations. The earlier two-step third-photo preparation was unnecessary overhead and is not the future template.
