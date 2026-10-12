# Six fixed logo positions (r81)

Campaign overlays use top-left, top-right, bottom-left, bottom-right, top-center or bottom-center. The script aligns the visible authentic logo ink to the shared safe bounds: 6.5% of the short edge, with the existing story top-safe area. Center positions use the horizontal midpoint of those bounds, rounded to a whole pixel.

## Choosing a position

For ordinary photo exports, use `logo_anchor: "auto"`. `scripts/fixed_logo_slots.py` evaluates all six positions on the final crop; it does not search arbitrary coordinates. `scripts/compose_image_set.py` records the result in `logo_placement` and saves a separate `*-six-slots.jpg` review sheet beside the overlay. The sheet is diagnostic and is never a campaign delivery asset.

A candidate must have adequate contrast at native size and 360px width, a quiet expanded background region, and no intersection with the supplied product or artwork exclusions. Passing candidates rank by minimum native/mobile contrast, background variation, edge density and distance from exclusions. Exact ties use the stable order above. Measurements and rejected-candidate reasons remain in the manifest. This is a deterministic screening rule, not object recognition.

Supply measured source-coordinate bottle bounds and inspected packaging/prop exclusions. Broad rectangular exclusions can conservatively reject a visually clear region beside an irregular object; retain that limitation for independent review. Never change measured bounds merely to obtain a pass. Card adapters must additionally protect actual labels, headings, ingredient artwork and reflections.

If every position fails, always use the best of the six positions (r82). The preview labels it **BEST CANDIDATE - REWORK**, and the output retains `needs_rework` as an advisory observation. Placement imperfection alone does not hold delivery or require regeneration. Keep the actual defect recorded without claiming a visual pass; source and technical requirements still apply.

## Preserving existing artwork

Overlay-only corrections reconstruct the authentic original from its compositing layers. Preserve the photograph, crop, mark size and ink, and every pixel outside the old/new logo ink. The helper supports already-sized authentic marks via `preserve_exact_size=True`; ordinary new exports retain their established size. Do not use inpainting or an added backing panel to hide an old logo.

Historical manifests and renderer revisions remain evidence. New card and celebrity adapters must opt into this rule without changing historical replay. Existing suitable template anchors are recognized fixed positions; scripted video identity endings keep their separate design.

## Rollout status

The ordinary selector and opt-in card/celebrity adapter are installed after independent review. All 47 ordinary-selector checks and 26 card/selector checks passed against the live files. New cards opt in with `logo_placement_revision: "six-fixed-slots-r1"`; they reserve actual text, illustrations, reflections and protected subjects. Fresh card renders choose one global ink color; historical overlay-only corrections preserve their exact original ink and size.

Previously delivered free-position corrections are being re-evaluated. Deployment does not itself establish that a file has been re-rendered, visually reviewed or replaced in Drive.
