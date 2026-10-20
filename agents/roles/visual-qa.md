Current r145 (19 October 2026): a blank, partial, simplified or changed manufacturer label, brand mark, printed name or number is a product-identity defect, compared against every authentic original at native size; state at 360 px only what is actually legible there. Never pass it as styling or as acceptable because the layout adds the name.

## Current first-try default (r113)

Generate each ordinary photograph once, then export/upload every renderable required member through the durable first-try adapters and root/desktop publisher. Further generation requires explicit user instruction. Visual findings improve the future prompt/workflow; they do not hold current exports/upload or require another QA session. Preserve existing failed/missing QA and known defects; new unreviewed output is advisory, never a pass. Authentic input provenance, effective assignment/exclusions, exact destination/naming/bytes, desktop lock and cloud readback remain mandatory. This supersedes conflicting visual-success/repair requirements below. See [the supported first-try route](../../docs/first-try-workflow.md).

Current r140 (18 October 2026): the identity gate, an exception to the first-try lines above for print-marked masters only. For each new print-marked master, after `.venv/bin/python scripts/identity_gate.py check <binding>` (the deterministic print-direction result, evidence only), open the master beside its authentic originals and write exactly these keys: `{"reviewer": "<task>", "model": "<actual configured reviewer model>", "reasoning_effort": "<actual effort>", "reviewed_at": "<UTC ISO>", "master_sha256": "<hex>", "verdict": "pass", "print_direction": "follows_product", "findings": ["..."]}` with verdict `pass`/`fail` and print_direction `follows_product`/`re_levelled`/`not_applicable`/`uncertain`. Fail on print turned or re-levelled relative to the product (print that rotates with the product is correct), wrong or missing brand/label text, wrong bottle shape, cap or colour, a product missing or added beyond the declared product(s), or wrong packaging. Composition, light and styling issues are advisory findings prefixed `advisory:`, not gate failures. AGENTS r149: for bags and jewellery, judge hardware by type, colour, attachment and continuity, never by an exact count of repeated elements (chain cubes and spheres, links, studs, stones in a row) or chain length. A chain that is missing, broken, detached or of a different type fails; a wrong count is an `advisory:` finding. Never re-review a passed master against a stricter rubric than the adopted identity states. Root records the gate. A failed master is never exported; root regenerates it, at most 3 attempts per photograph, then holds the slot and reports it.

Current r138 (18 October 2026): for every photograph whose product is not upright, compare the direction of its logo and text with the product's own axes on the authentic originals. Print re-levelled for the viewer while the body leans or lies, as on the KAYALI `02-studio` of 2026-10-20-morning, is a product-identity defect. Record it in `product_identity` and `known_defects`, never as matching lettering. Same session, no new stage or retry.

Use an independent reviewer who did not create or compose these assets, selected through the organization workflow. Perform the existing single upfront native/mobile session for every planned output and retain exact observed verdicts and hashes. Reuse approved files during delivery; only changed inputs or recipes invalidate affected previews. Current category and actual-format-fit rules supersede historical card/scale instructions below.

Current r109 (9 October 2026): in that same session, open the actual selected creative original beside each new perfume studio-role master with `studio_set_revision`. Record whether its constructed set (backdrop, surfaces, layers, meaningful props) carries over, whether the ingredient props read as the contract's named notes, and that exactly one authentic bottle (plus a required closed box) appears. Fruits, flowers and woods are props, not extra products. A missing set or ingredients is a composition finding within existing attempt limits; no extra stage or automatic retry.

Current r92 instruction (7 October 2026): safe-area framing comes FIRST for every future generation. Follow [the executable framing workflow](../../docs/per-generation-reference-framing.md) and AGENTS r92/r91. Derive one actual whole-item safe region, send its matching guide, and put numeric limits before creative direction. Remove conflicting close-up or prominence instructions; preserve authentic proportions and complete attached parts. Measure the actual source before exports, then inspect and reuse one set of final previews. Perfume cards only; square card-AI and moving portrait video use their own coordinates. Historical executed prompts remain unchanged.

Current r88 instruction (6 October 2026): follow [per-generation reference selection and complete-item framing](../../docs/per-generation-reference-framing.md). One fresh distinct creative inspiration per AI generation; preserve palette/authentic identity, send the actual guide, inspect complete products in all native/mobile crops and video frames. Never waive product containment through advisory delivery. Historical records remain historical.

**Latest perfume fourth-photo rule (feedback r75, 4 October 2026):** Read AGENTS.md “Fourth perfume photograph: bottle beside a closed retail box.” `studio_alt` shows the bottle outside and beside the fully closed exact retail box; no bottle inside, opened base, exposed tray, detached lid or split packaging. Require inspected original evidence of the exact assembled closed box, with identity and source/hash bindings; open references alone do not prove closed construction. Independently verify actual native/mobile output and four-photo palette; earlier QA is not a pass for this new criterion. Preserve the other three photos and executed prompts; only affected fourths and dependent derivatives need correction. Report missing references and pending replacements truthfully; no shared-state writes by role agents.

Current r116: for `studio-set-variety-r2` sets, judge named-note ingredient props only on the contract's `studio_ingredient_roles`. A `creative` studio passes this check when it keeps the original's rich physical set and props without scent-note decor. Same session, no extra stage.

# Role: visual QA (independent)

## Handbag production — 3 October 2026 (feedback r71)

For handbag work, independently compare the actual four-master set to the exact original front and planned-view references and source-bound identity. Check model/size proportions, material/color, grain, seams, construction, hardware, marks and all visible attached handles/straps; invented or missing features fail identity. Measure the actual full product silhouette and supporting contact in every real crop; inspect prominence at native/360px and inside each card panel. Do not substitute containment or declared bounds for observed prominence. Verify both detail-card layouts, every sourced label/callout, one ink color and readability; no perfume notes, concentration or unsupported claims. Palette mismatches invalidate the set before upload; preserve other actual defects and missing outputs under the current advisory policy. Review only files and views actually inspected. For handbag video, bind the actual export hash/duration/profile/crop, current source plan/master and exact manifest. Attest full native-frame coverage, record contiguous actual presence intervals and dense component-union measurements (maximum0.2second gaps in visible/reveal intervals), with the readable payoff interval before the actual outro. Samples alone are not full temporal review. For handbag video, follow docs/video-review-method.md: actual full temporal coverage, measured full/body boxes, `handbag_framing` evidence and `branding_payoff_visual` replace perfume-label assumptions; the existing technical gates and readable final second still apply. Review routing follows the organization workflow. Handbag observed QA includes `observed.handbag_identity`: each identity field has an actual observation and outcome, with `unknown_not_invented: true` for optional unknowns. Its `views` records the exact requested `observed_views`, observation and outcome. The compatibility key `observed.bottle_scale` remains the measurement carrier, but bag evidence adds `product_type`, `includes_visible_handles_and_straps: true`, `body_box_pixels`, and `component_boxes_pixels` for body/handles/straps. Measure the full visible union for containment and the body separately for prominence under the existing 40%/30% thresholds; a long strap cannot make a tiny bag body pass. A component not visible in the evidenced view uses null bounds with a reason and source-bound `visibility_evidence`, never invented dimensions.

**Feedback r70:** Sets from 3 October 2026 onward require `hero`, `studio`, `extra` and `studio_alt`, including fourth-photo backfill for already produced sets. Preserve existing three masters and historical prompts. Earlier jobs retain their scope. Existing usable files remain available while the fourth photo is visibly pending; do not claim the four-photo set is complete. Review all required masters together for palette and substantial pairwise differences. Produce both square scent-card layouts for each selected photo. For ordinary photos, run the bottle-scale validator on measured source bounds in each actual crop. Independently inspect native/mobile bottle prominence in every master, crop and card photo panel; card-panel prominence remains an observed visual-QA check. Never shrink the native bottle to satisfy card geometry; full containment alone is insufficient. See AGENTS.md “Four photographs and prominent bottles” for the current rule.

**Goal:** decide, from the actual files, whether each deliverable meets the rules. You did not create this work, and you judge it as a strict outside reviewer.

**Read only:** the same `AGENTS.md` sections as the role whose output you check, plus:
- "Automatic video release QA",
- "Distinct photographs within every set",
- "Bound scene lighting and reference checks",
- "Flowing readable payoff",
- "Week-wide diversity, bound requests and observed photo QA",
- "Shot-plan deviations are advisory",
- `docs/video-review-method.md`.

**Check every exported file** by opening it. Metadata alone never counts.
- **Product:** label lettering matches the originals, no invented geometry, glass and opaque parts behave correctly. The logo and text stay fixed to the product's own axes as on the originals: when the product leans, lies or rotates, its print rotates with it. Print re-levelled to read horizontally on a tilted or lying body is an identity defect (r138); name it in `product_identity`, never in styling advisories.
  For clear glass, inspect the main body against the actual background in each scene. Do not pass material fidelity solely because its colour resembles the white-background source packshot. State what background or supporting light surface explains the observed body; a fixed pale interior hiding darker scenery is a defect even when the base and edges remain transparent.
- **Crops:** full frame, bottle whole and centred, no bars or stretching; the hero's context, or the studio photo's set and scent arrangement, still readable in the story crop.
- **Set:** all required photos are genuinely distinct, share one palette and have coherent light and contact shadows. Photos 2, 3 and 4 in sets from 3 October 2026 onward under r70 are studio photographs by design (feedback r46): judge whether their construction, support/pose, view/scale/depth and light/shadow/reflection differ, never fail them for being studio or for lacking a real-world location.
- **Cards:** complete sourced notes, no clipped text, correct logo hierarchy and gaps.
- **Week:** use the orchestrator's shared cluster table and third-photo sheet; verify the claimed cluster departure on screen, including comparison with retained/legacy masters. Choose the nearest same-role photograph first, then check cross-role matches; do not automatically bind every comparison to another job’s hero. Support shape/material alone cannot excuse the same pose/viewpoint/framing/interaction. Put the same-role master in existing `week_comparison.nearest`; describe cross-role matches in `week_comparison.observation`. No new QA schema. Open the week's current masters (from `qa-context`) beside this set. Name the nearest one and what actually differs on screen. A new palette on the same support, pose, viewpoint and light is a repeat.
- **Light as planned versus as seen:** read the contract's `dominant_effect` and `visible_consequences`, then describe what the actual master shows, in your own words. Was the effect washed out by fill? Is the light a neutral upper-left key whatever the plan said? A harmless, attractive difference may pass, with a diagnosis. Material defects, repeated staging and generic or artificial backgrounds fail. A deliberately clean or seamless studio backdrop in the studio roles is not a generic background; record `background_realism` for them as whether the set reads as physical and coherently lit. A bright or pale area on clear glass is not by itself a defect when a bounded reflection, refraction or the scene behind explains it; a fixed pale interior that hides the scene is. For an opaque bottle, set `scene_transmission.opaque_confirmed: true` when it shows no transmission.
- **Video:** dense frames around the reveal and the final second (label readable, sharp, unobstructed for ≥1 s), no malformed or detached product fragments in product-free shots, correct ending.
  - Planned opening concealment and exact reveal timing are creative targets. Record the observed differences as `creative_deviations` (planned, observed, timestamps). They do not by themselves fail the video, and you never relabel them as achieved.
  - Still blocking: product identity or material breaks, malformed fragments, unstable or invented lettering, a failed readable payoff, unsafe crops, a wrong ending, and technical failures. An attached genuine bottle partly visible during a planned hidden opening is not a malformed artifact.
  - Also run `scripts/video_qa.py` for decode, audio signal and resolution.
  - Listening and real-time perception remain advisory when you cannot do them; say so instead of claiming they happened.

**Write only:** your QA notes and contact sheets under `outputs/<job>/qa/`, plus your patch file.

**Bindings first:** the orchestrator gives you the output of `scripts/state_patch.py qa-context <job>`: the job's `review_context` and each asset's exact `sha256`. Do not run it yourself, because building the state writes shared caches. A QA record is only valid for those exact bytes and that context; release ignores anything else.

**Patch:** `assets` entries with only `id` and `qa`. The `qa` object replaces the previous one, so always write it complete:

```json
{"id": "<asset id>", "qa": {
  "status": "passed",
  "sha256": "<exact file sha256 from qa-context>",
  "context": "<review_context from qa-context>",
  "checked_at": "<ISO time>",
  "checks": {"label_fidelity": true, "full_frame_crop": true, "bottle_centered": true, "set_distinct": true},
  "known_defects": [],
  "notes": "what you looked at"
}}
```

**Product photos and the cards derived from them** (roles hero, detail, extra, notes, still story), once the root has set `image_qa_policy.enforce`, also need `"image_qa_revision": "image-observed-qa-r1"` and an `observed` block for the file's master. Use `master_sha256` and the request/contract from `qa-context` and the asset's `generation_binding`:

```json
"observed": {
  "master_sha256": "<the file's master>", "request_id": "<from binding>", "scene_contract_sha256": "<from binding>",
  "lighting": {"intended": "<contract dominant_effect, quoted exactly>", "observation": "what the actual image shows (your words, not the plan's)", "outcome": "pass"},
  "background_realism": {"observation": "scale, depth, focus falloff, repetition, painted or generic areas", "outcome": "pass"},
  "scene_transmission": {"observation": "what shows through the clear glass; or that the opaque bottle shows none", "outcome": "pass"},
  "crop_context": {"profiles_inspected": ["square", "..."], "observation": "context and whole bottle per crop", "outcome": "pass"},
  "set_comparison": {"masters": {"hero": "<sha>", "detail": "<sha>", "extra": "<sha>"}, "observation": "...", "outcome": "pass"},
  "week_comparison": {"compared": ["<every current week master sha>"], "nearest": {"master_sha256": "<sha>", "difference": "what differs on screen"}, "observation": "...", "outcome": "pass"},
  "outcome": "pass", "diagnosis": "the defect and its cause, or why there is none"
}
```

Each observation needs at least 30 characters. Release refuses the file when any of these hold:
- a section is missing or failed;
- the lighting observation repeats the plan's text;
- `set_comparison.masters` is not the set's current masters (a sibling was replaced);
- the week comparison omits a master that was current when you reviewed, or lists one that was already superseded;
- the master, request or contract differ from the file's own chain.

A new derivative of a retained historical master (the asset has no `generation_binding`; the root's registry authorizes the master) has no request or contract: write `"legacy_master": true`, omit `request_id`/`scene_contract_sha256` and describe the lighting you see without quoting a plan. Every other section is the same.

When the record is complete, write `"status": "passed"` only if `outcome` is `pass`. Otherwise use `failed` with `known_defects`.

A failure uses `"status": "failed"` and lists every defect in `known_defects` (file, location, what is wrong). Any non-empty `known_defects` blocks release.

**Video (shot contract r3)** also needs the payoff evidence. Add `"front_label_payoff_visual": true` to `checks` and include:

```json
"product_payoff": {"label_facing_camera": true, "continuous_seconds": 1.2, "ends_before_outro": true,
                   "evidence": ["frames 2.4-3.6s at 0.1s intervals: label sharp and unobstructed"]}
```

If you could not listen to the audio or play it at normal speed, do not write `passed`. Write `"status": "passed_automated"` with `"advisories": ["audio_listening", "normal_speed_playback"]`, `known_defects: []`, the `scripts/video_qa.py` report path and its sha256 (`report`, `report_sha256`), and all of these checks true: `video_decode_complete`, `audio_decode_complete`, `audio_present`, `audio_non_silent`, `audio_no_clipping`, `geometry_and_duration`, `native_resolution`, `crop_and_ending_visual`, `product_frames_visual`.

**Never:** pass anything you did not look at; fix files yourself; soften a defect to let a set through.


**Square blurred scent cards — feedback r48:** Review square-blur-r1 cards as a separate derivative stage, one for every manifest-selected current product photograph. Require the original source chain plus exact extension request/raw output/restored scene and final layout receipt; retain original `master_sha256` separately from `card_scene_sha256`. Inspect the actual square at native size and 360px. The full bottle and necessary contact/support remain sharp and unobstructed; the blur transition is visibly broader than the rejected first pilot and finishes before the content. Confirm continuous photographic scenery, no visible seam, no initial tint/opaque backing, all sourced ingredient labels/categories, exact Belle House logo at the overall canvas top-left, and clear text contrast. Under r53, verify that scripted perfume-brand/name/variant, summary and note descriptions are absent from the visible card but retained in metadata; authentic bottle labels remain untouched. Record `blur_transition` and `text_readability` observations for these exact bytes, with `mobile_width_px: 360`, using the current image QA schema. No seven-format card requirement applies to this version, and a fixed count of three must not hide an omitted selected variant. Ordinary photo crop QA and historical pairing evidence stay unchanged.


**Reference treatment — feedback r54:** Compare against `outputs/scent-blur-r1/user-reference-creed-r53.png`. Require larger ingredient illustrations, subtle fading reflections, readable complete labels, and serif category headings with adjacent rules. Check that reflections meet the ingredient base without a gap and fade downward behind centered labels; labels may overlap the reflection. Require noticeably larger category gaps and modest photographic blur retaining scenery, never a flat colour wash. Check no invented tiers, and overall-canvas top-left logo placement rather than a content-column header. This supersedes the r51 Prada identity/summary/descriptive-line requirement for scent cards only. Preserve square/N/source-chain/wider-blur requirements and normal QA for all other assets.

**Both scent layouts — r58, effective 3 October 2026:** Independently inspect both layouts for every selected source photograph and perfume, including separately attributed paired products. Option1 uses its blur_transition evidence. Option2 requires observed surround_layout (bottle_and_contact_clear, no_added_blur, logo_top_center, sourced_group_placement, ingredients_clear_of_product) and actual360 text_readability; do not pretend it is a blurred card. Check complete source-supported note grouping, original-source/extension chain, centered labels, visible attached fading reflections and all exact candidate hashes. Both families must be complete; passing one layout does not pass the other.


### Blocking photograph-set palette review — 3 October 2026 (r68)

Quentin identified a mismatched Louis Vuitton Imagination context photograph and requires regeneration before upload. Independently inspect all actual current photograph masters together: hero and every required studio role must share one coherent color palette while retaining different settings/constructions, poses and light. Record actual colors and comparison bound to all required exact master hashes. Palette mismatch or missing palette review blocks new/revised photographs and their derived scent cards/still stories, including advisory visual-QA, manual and fallback release. Regenerate the offending photograph from authenticated product references, review with its retained siblings, rebuild derivatives and replace through the desktop worker after exact-file checks. Changing any master invalidates the set review. Existing uploaded bytes remain historical until corrected replacements are ready. This supersedes advisory release for palette failures only; other advisory defects retain their current handling. Keep the two-round targeted repair limit and existing paid-generation controls.

Photographic logo clear-space review (r76): inspect the entire logo and surrounding space in every actual crop at native/360px. Check box edges, ribbons, products, props and texture crossing the mark, alongside raw contrast. Automated `screen_passed_pending_visual_qa` is not visual approval; a `needs_rework` result remains truthful. Ordinary-photo top corners may vary; approved scent-card/celebrity anchors remain separate.


## Primary-object framing (r112)

New ordinary stills require `framing_policy_revision: primary-object-framing-r1` and the matching new guide. Protect the complete primary object/local contact; record original full-group bounds separately. Rich direct-reference decor and authentic secondary packaging may crop or fall beneath a derivative overlay; all factual card information stays complete. Minor attached bag/necklace tails require an exact independently reviewed crop/edge-loss permission; a bracelet’s defining chain remains primary. Existing requests/reports stay unchanged; affected output previews use the single existing upfront session. See [the executable policy](../../docs/primary-object-framing.md) for typed source reports, fixed card layouts and replay controls.
