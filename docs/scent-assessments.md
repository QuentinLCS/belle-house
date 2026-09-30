## Scent-card photo choices — 28 September 2026

For each perfume, deliver the full scent list paired separately with all three current product photographs: context hero, scent studio, and the distinct third scent photograph. Each pairing receives all six current image formats, including collage-wide. This supersedes exclusive use of the third photograph in the scent card, not the requirement to create/export that third photograph. Reflow existing clean masters, complete sourced notes/descriptors and fixed spacing with scripts; no new model call for pairings or formats. Keep the bottle inside each panel and inspect all layouts. Celebrity editorials and rejected/historical attempts are not product-photo pairing sources.

The original third-photo cards retain `04-scent-list-<format>.png` and their Drive IDs. Additional choices use `04-scent-list-with-context-<format>.png` and `04-scent-list-with-studio-<format>.png`. Notes companions are explicitly bound to the current notes family; separate variant slots allow updates without overwriting another pairing. Count this as one scent-list creative role and all 18 deliverable files. Fresh exact-file QA/provenance precedes automatic acceptance and scheduled desktop delivery; no fabricated clicks or manual connector uploads.

# Scent and creative assessments

Before preparing a new perfume brief, build its read-only Scent & concept view in the local website. Start with the pilot and prepare other perfumes as they enter production; do not invent assessments for unresolved variants or bulk-generate work. The same assessment guides the hero, scent-notes card, detail and story video.

## Research

1. Resolve the exact product, concentration and reference presentation. Prefer the official brand page; retain source URL and check date. Do not borrow notes from a similarly named flanker or a different concentration.
2. List every publicly disclosed note/accord found in the checked sources. Distinguish brand-confirmed notes, secondary-source reports, conflicts and unknowns. A partial official description is not a complete formula. Do not invent a top/heart/base pyramid, percentages, numerical intensity or hierarchy.
3. Keep literal ingredient/INCI information separate, with exact source/label and date when available. Never translate an allergen or marketing note into an unsupported botanical ingredient claim. Unknown means unknown, not absent.
4. Summarize the fragrance's described character. Label sensory/creative interpretation as interpretation, and never imply we have smelled a perfume when we have not.
5. Assess each proposed flower, wood, fruit, material, setting, palette, light and motion choice: factual or aesthetic basis, intended impression, status (current draft / alternative / proposed / unsupported), and potential misleading implication. A note's presence alone does not prove it should visually dominate. No forced minimalism or prop limit.
6. Explain how this translates to every required image/video. Assess actual draft choices honestly, including where they diverge from the intended scent or remain generic. Use source facts and current user feedback, not claimed sales performance.

## Local storage and website

`data/state/reviews/<job-id>.json` contains `scent_assessment`; the existing evidence and approval signatures include it. Fields:

- `revision`, `checked_on`, `product` (exact `product_name`, `concentration`, `size`, `official_url` matching the parent evidence).
- `summary`, `scope`, `character`, `character_source`; `sources` with stable `id`, `label`, `url`, `checked_on`.
- `notes`: stable `id`, `name`, `kind`, `description`, `evidence`, `source_id`, and explicitly interpreted `visual`.
- `ingredients`: `status`, `items`, `distinction`; `unknowns` as an array of strings.
- `choices`: `category`, `status`, `element`, `reason`, `basis`, `caution`.
- `quick_view`: concise, machine-prepared display synopsis; `elements` (icon, label, reason, choice_index pointing into choices), `palette` (hex color, label), and `watchout`. These are creative proposals, not additional verified scent facts. Keep the short synopsis consistent with the full assessment.
- `deliverables`: `role` and `plan`; `continuity`; `draft_assessments`: `asset_id`, `title`, `assessment`.

This is a machine-prepared explanation, not an editable direction form or another approval step. Users continue giving feedback on drafts. The server shows pending if no assessment exists, and stale if its product binding no longer matches. It does not display the old notes as belonging to a new variant. Assessments are not transferred between unrelated jobs automatically.

Read the assessment before both image and video prompts, and record `assessment_revision` on future generated asset records. A changed assessment invalidates current draft context and final delivery approval; old feedback remains in event history. Source notes are not user-approved design rules. Do not retroactively claim older drafts were generated from a newly written assessment.

The daily preflight prepares missing assessments for the next active perfume before generation. Cache and reuse unchanged research. No AI generation call is needed just to display this view; sourcing failures leave a clear pending/partial status rather than invented facts.

Current set translation follows docs/generation-inputs.md: context hero, distinct studio/detail, explanatory notes card, and story continuing the hero. Explain palette/light continuity without forcing every cue into every frame. Top/heart/base is optional and source-dependent. Preserve earlier assessment snapshots and original asset revision bindings when creative plans change.

Current role contract 2026-09-27-r4: Confirmed three-image sequence: (1) simple 3:4 context hero, bottle first, without needing every scent element; (2) richer, more colourful 1:1 studio composition arranging the bottle with all source-verified disclosed scent notes/accords; (3) 1:1 scent list using text and small images, directly echoing the studio composition’s palette, materials and scent visuals. All scents means the verified disclosed set, not a complete formula or invented ingredients. Top/heart/base only when sourced. Keep exact bottle and branding across the set. Story remains 9:16, target four seconds, extending the context hero. This approves role structure, not any existing draft, aesthetic, spending or delivery. Record why the studio symbols represent the verified disclosed notes and how the notes card echoes them. Hero can omit explicit ingredients.

## Scent card refinement — 2026-09-27-r5

Scent-card preference: individual transparent PNG cutouts without circular crops; clear top / heart / base layers and every note within the selected sourced pyramid. If sources conflict, choose and attribute one reference pyramid, keep alternatives separate, and distinguish secondary reports from official highlights. Notes are not a complete formula. Match the studio palette; label abstract accord symbolism. This is image feedback, not a video style vote or delivery approval.

Optional pyramid schema: `source_id`, `status`, `layers` with `id`, `label`, `label_vi`, `note_ids`, and a source-selection explanation. Each note can have `name_vi`, `tier`, `tier_source_id`, `reported_name`, `preview_path`. Keep `alternative_pyramids` separate and summarize their conflicts in visible unknowns; never silently union their lists.

## Scent-card sensory descriptions — 28 September 2026

Add a short Vietnamese scent-character summary and concise descriptions beneath individual note labels, following the explanatory approach of Belle House’s Mango Skin card (https://www.facebook.com/photo.php?fbid=122118911997464999), visually inspected on 28 September. Preserve all notes, sourced tiers, left alignment, transparent cutouts, photographic panel and palette; no footer or engagement question. Ingredient English names remain in source metadata while the secondary printed line explains their smell.

Prefer the exact variant’s official brand wording for the overall character and specific notes. Where a generic note glossary is needed, record `basis: general_note` separately from `brand_product`: this explains a note, not a complete formula or its strength in this perfume. Do not invent sweetness, tropicality, percentages or a pyramid. Preserve existing source conflicts.

`notes-spec.json.descriptions` stores a revision, summary and exact note-ID map; each entry has `text`, `source_url`, `basis`, and `checked_on`. `compose_image_set.py --notes-only` reflows every profile without a model call, validates complete descriptor coverage and text bounds, and records the copy in the layout receipt. New cards require descriptors under `scent_card_policy`; legacy originals stay untouched. Evidence-only explanatory copy lives in `scent_card_descriptions`, bound to the current assessment revision and exact new file hashes. This does not rewrite product facts or claim prior images used later prompts. If actual fragrance facts change, revise the scent assessment and revalidate affected media. Fresh QA and automatic acceptance precede normal background delivery; changes replace existing Drive files.

## Distinct scent photographs, collage exports and readable files — 28 September 2026

The scent card now has its own freshly generated photograph: same palette/lighting family as the scent studio, different composition. Do not reuse the hero or studio photograph. Bind `notes_source`, its hash and both `paired_photo_sources`; the compositor rejects reused pixels. Also export the third photograph as a standalone additional image in every supported format, alongside the complete reflowed scent card. Keep sourced sensory descriptions and all note labels.

Add `collage-wide` (2:1) for the supplied Facebook wide top tile; use `square` (1:1) for bottom tiles. This is a placement option, not a guarantee of Facebook's collage algorithm. Keep core formats. Frame the single landscape master to support every intended crop; hold an incompatible source rather than generating a separate image for each format. Never pad or cut the bottle. Existing celebrity/video families retain their separately reviewed safe formats.

Delivery names use role and format: `01-context-feed.png`, `02-scent-studio-collage-wide.png`, `03-scent-photo-square.png`, `04-scent-list-square.png`, `05-celebrity-story.png`, `06-video-story.mp4`. Product/date/slot remain in the enclosing perfume folder. Exact hashes belong in receipts. Renames must preserve verified Drive identity, avoid collisions and be recorded; revised bytes replace that same file. Automatic acceptance and the scheduled desktop worker remain responsible for release after current QA, timing and destination checks. No routine manual review is required; integrity verification remains automated.

### Latest clarification: one master, scripted formats
Generate one landscape master per photograph. The distinct third master is shared by its standalone photo family and the scent-card panels. All square, feed, story, landscape and 2:1 outputs come from cropping or card reflow scripts; never make an AI call for each format. Plan source framing for the widest and narrowest intended crops before generation. An incompatible master requires a deliberate source-level correction, not automatic per-format generations. The earlier two-step third-photo preparation was unnecessary overhead and is not the future template.

Render all future photo pairings with `python scripts/compose_image_set.py <spec> --notes-pairings`. Bind `paired_photo_bindings.context` and `.studio` to current clean source paths, SHA-256 and inspected subject boxes; the distinct third source stays in `notes_source`. Use a new output revision. Register the two companion families under the current notes primary; keep exact-file QA and source audits for every export.

### Additional disclosed notes and comparison posts
Preserve official top/heart/base assignments without assigning other descriptive notes to a tier by inference. When the brand discloses additional notes without their position, keep a separate additional-notes group; the shared compositor supports a fixed compact four-section layout. Check every exported format. Exhaustive official lists use the compact high-count preset rather than dropping notes.

A multi-product comparison keeps each exact product's scent card separate, with all three photo pairings and all current image formats. Bind `notes_product` to a stable product slug in its delivery slot and readable filename, so companion pyramids cannot overwrite one another. Use distinct source assessments; never blend two products' notes into one alleged formula.
