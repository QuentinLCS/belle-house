# Source-bound product carousel (`source-product-carousel-r1`)

A separate successor route beside the r126 Bvlgari editorial ([source editorial](source-editorial.md)). It never broadens `source-editorial-graphic-r1`: that route, its binding schema and its history stay byte-identical.

Root's decisions (14 October 2026) cover two rows of source revision `b36a2126…a1d7`:

| Job | Row | Members | Basis |
|---|---|---|---|
| `2026-10-27-evening` | 127 | 5: a product-free generated cover plus 4 persona slides | The sheet's five-slide 1080×1350 brief |
| `2026-10-26-morning` | 121 | 8 section slides of 3 items (24 items) | Root's presentation choice, not an inferred sheet slide count |

## Deliverable

- One numbered 1080×1350 (4:5) slide per member: role `carousel-NN`, slot `carousel-NN:carousel-4x5`, file `NN-<member slug> - Portrait - 4x5.png`. The size is route-local; `config/export-profiles.json` is unchanged.
- **Cover:** a generated Halloween scene with no product, bottle or brand. The sheet title and the Belle House logo are added deterministically.
- **Persona:** one directly generated scene of one authentic perfume. Text is the sheet persona and the sheet product name. Logos are the authentic brand logo and the Belle House logo.
- **Section:** one directly generated scene of three authentic perfumes. Text is the sheet section title and the three sheet names. Each item gets its own brand logo, plus the Belle House logo.
- Every visible line is an exact sheet quote.
- Decor phrases are sheet quotes. They are sent to the generator as decorative objects only, never as ingredients or scent claims.
- No ordinary five-photo family, box, scent card, celebrity, video or story. No cutout-composite branch.
- The caption (`caption_claims`, Marketer Action quotes) is metadata only. It is never rendered, published, commented or messaged.

## Binding (`production_scope.carousels.<job>`)

The exact schema lives in `scripts/source_carousel.py` (`KEYS`, `FORMAT_KEYS`, `ITEM_KEYS`, `MEMBER_KEYS`, `IDENTITY_KEYS`).

- **Source fields:** row, brief, file ID, tab, sha, assignment Quentin, `supersedes_hold_reason` (null or the exact queue hold reason), and the instruction receipt pin.
- **`format_decision`:**
  - `kind: root_carousel_choice`, size `[1080, 1350]`, profile `carousel-4x5`, `recovered_history: false`.
  - `member_count` and `item_count`.
  - Basis: `sheet_quote`, or an explicit `root_choice` note.
- **`items`:** every declared sheet item, in sheet order, with a unique exact `sheet_name` quote and its brand.
  - `identity` is either `null` (intake missing) or `{brand, product_name, concentration, size, review pin, originals [pins]}`.
  - Validation keeps all declared items even when some identities are null. It refuses a dropped, renamed, reordered, duplicated or substituted item.
  - The validator cannot detect a sheet item that root's binding never declares: there is no generic sheet parser. Root's exact list and the declared `item_count` are the authority.
- **`scene_theme`:** either `null` or one short exact sheet quote (at most 3 words), such as row 127's `Halloween`.
  - It is the only source of a seasonal or theme word in prompts. Row 121's scent sections bind `null`, so they never receive "Halloween".
  - An invented or unquoted theme fails validation. Removing or changing the theme re-hashes the binding, so earlier requests no longer replay.
- **`members[].lighting`** (mandatory, r124 mirrored route-locally): `{lighting_choice_revision: lighting-choice-r1, light_setup, sources, palette}`.
  - `light_setup` uses the typed `image_set_direction.VOCABULARY['light_setup']`.
  - `sources` holds one to three `{role, colour}` plain phrases. The `key` source is listed first and only once.
  - `palette` holds one to four phrases. It colours backdrop, surfaces and props only.
  - Any setup or colour is valid (neutral, cool, warm, coloured or mixed). There is no default, quota or warm fallback, so root chooses each scene's light.
  - The compiler states the setup and key colour before the creative original, and tells the model to take that original's materials and atmosphere but not its light. Product slides also say that authentic bottle and natural decor colours never change.
  - The request pins `lighting_choice_revision` and the exact `lighting`, and every gate re-derives the body from the live binding, so a changed light fails preflight, chain and delivery checks.
  - The ordinary r124 compiler, its historical requests and the shared config are untouched.
- **`members`:** a contiguous index from 1.
  - A cover is member 1 and depicts no item.
  - A persona depicts one unsectioned item.
  - A section depicts exactly its three items, in sheet order.
  - Item lines must name every depicted item exactly.
- **Effect on scope:** a valid binding moves the job to `carousel_drafts`, never `ordinary` or `editorial_drafts`.
  - An invalid binding: `carousel_binding_mismatch`.
  - A job named in `carousels` plus `editorials`, `source_holds`, or an exception or primary binding: `scope_binding_conflict`.
  - A shared `(date, slot)`: `carousel_slot_conflict`, and every record there is held.
  - An unknown job: a `binding_without_source_row` notice, and nothing is created.
  - When the key is absent, the projection is byte-identical (no `carousel_drafts` bucket).
- **Ordering:** root removes `source_holds.<job>` and adds `carousels.<job>` in **one** `state_patch`. A half-applied patch shows up as a conflict hold.

`require_carousel(root, job, purpose=…)` re-reads the live row, assignment and receipt every time.

### What runtime enforces and what root must review

There is no natural-language sheet parser, and nothing here claims semantic proof that a binding is complete.

**Enforced at runtime, on every gate:**
- the declared `member_count` and `item_count` equal the actual lists;
- every item, section title, line and decor phrase is an exact substring of its live sheet column;
- items keep sheet order, with unique ids, names and slugs;
- every declared item is depicted exactly once, and every section has its own member with exactly three items;
- the size is exactly 1080×1350 and the chosen light is present.

**Root-reviewed declarations at adoption:**
- the item list is complete, with no silent omission;
- the persona, section, theme, title and decor choices are right;
- the counts are right. Required adoption proof:
  - Oct 27 (row 127): exactly 5 members, a cover plus 4 personas over 4 items.
  - Oct 26 (row 121): exactly 8 sections × 3 = 24 items.

Root owns that proof. The validator only refuses a binding that is internally inconsistent or not quoted from the sheet.

## Identity

`verify_identity` uses the item's pinned factual review, not a generated master or a catalog cutout:

- product name, concentration and size must equal the review (`identity_variant_mismatch` otherwise; for example a 100 ml claim against the 50 ml Black Orchid EDP review);
- every original must be one of the review's inspected `bottle_references.views` and keep its exact bytes.

- the declared item brand must be the review's own brand:
  - if the review has a `brand` field, it must match the declared brand by canonical key;
  - otherwise (real perfume reviews have no top-level brand), the sourced review `product_name` must begin with the brand, or with an alias of that brand's QA-passed brand-logo registry entry, as exact whole words (case-insensitive);
  - anything else fails closed (`identity_brand_mismatch` / `identity_brand_unsupported`). A coinciding name, concentration or size never vouches for a foreign or unseen brand, and no new aliases are invented.

**Metadata-only review updates.** Root may later add a motion brief or video assets to a pinned review, which changes its hash but not its facts. The exact pin still decides first. Only when a `data/state/reviews/<job>.json` pin no longer matches does `verify_identity` read the one root-installed exact preimage at `data/state/retained-review-preimages/<pinned sha256>.json`:

- the preimage must hash to the pin, and both files must be regular files reached without symlinks; each is hashed and parsed from one read, and duplicate JSON keys are refused;
- the live review must equal the preimage canonically after dropping only the top-level `motion_brief` and `assets` keys on both sides. Any other change (facts, subtitle, references or their order, unknown keys, `product_type`, revision markers, `true` versus `1`) fails;
- identity is then checked against the preimage, and the returned identity keeps the original pin. Requests, chains and body hashes are never re-pinned.

Nothing else is searched: state-patch backups, outputs and journals never count, and nothing is cached or written. Backups are pruned to two and cleanup may remove them, so the retained store is separate canonical state that pruning and cleanup do not touch. Root installs each preimage once, under the desktop lock, from exact verified bytes.

Identity is checked per member, at prepare, dispatch, chain verification and every delivery gate. A missing (`identity_missing`) or drifted item therefore holds only the members that depict it. Other members still prepare and deliver.

## Route

`scripts/source_carousel.py`:

1. `prepare(root, job, member_id, …)` is idempotent per member.
   - It writes only the request file, plus any lossless sheets.
   - Inputs, in order: authentic originals first, the creative original next, the deterministic 4:5 guide last; at most five inputs.
   - The originals are sent directly when there are at most three. Otherwise each item's originals are packed into one lossless sheet (`source-carousel-lossless-sheet-r2`).
     - Packing reuses `input_sheets`' r120 decoder and its profile-preserving PNG writer.
     - Each sheet keeps the exact ICC profile bytes of its item's originals. The request pins that profile (`icc_sha256` per sheet and per rectangle), and every rectangle is verified pixel-for-pixel on the encoded sheet.
     - Originals of one item with different profiles, or a profile beside none, are never colour-converted onto one sheet: preparation fails.
     - Because replay re-derives the sheet bytes, a stripped or changed profile fails dispatch.
     - Direct originals carry no new fields.
     - Provider handling of sheet dimensions or embedded profiles is untested.
   - The prompt is at most 150 words; preparation fails rather than truncating. A three-item section with long labels, several decor phrases and three light sources can reach the limit (the fixture worst case is 141 words), so root keeps decor and secondary sources compact.
   - The request records `automatic_retry: false`.
2. Root registers one `authorized` attempt for `(job, carousel-scene-NN)`.
3. `preflight_dispatch` re-derives the whole request from the live binding, identities and inputs, then calls `first_try_generation.require_new`. It writes nothing.
   - Like `prepare`, it also runs the full r83 inventory check (`drive_reference_review.validate_inventory`): complete listing, under 24 hours old, the active workflow run, every file reviewed in that run. Chain verification and delivery replay do not.
   - A request prepared in an earlier run, or from a listing over 24 hours old, therefore cannot be dispatched. Prepare it again from the new run's inventory into a new `out_dir`; the member folder of the old request refuses other inputs. Root then registers the attempt for the new request ID, since an `authorized` attempt names the old one.
4. One first-try call. Errors are reconciled; nothing is retried.
5. `bind`, then `render` to a fresh path, then `member_record` for root enrollment.
   - `verify_chain` re-derives everything.
   - The render receipt keeps the request and input pins, the brand logos, the Belle House logo and fonts, `quality_pass_claimed: false` and its known defects.
6. `coverage(root, job, records)` reports `required_members`, `present` and `missing` with honest reasons (`identity_missing: …`, `identity_variant_mismatch: …`, `not_rendered_or_not_enrolled`). Present members deliver advisorily under r113. A missing member never holds a present one.

### One continuous square scene, square output and moved rows (AGENTS r147 proposal)

Quentin rejected the label-repaired lemon-citrus master, three scenes split by white separators, and asked that every scent-guide slide be square. The repaired spicy master cannot be squared without clipping or covering the tall Poivre Samarcande cap.

- **Continuous square scene (`scene_repair_revision: source-carousel-continuous-square-r1`).** It is added to a label repair of a compact section member and changes only the prompt and the inputs:
  - The prompt asks for one square 1:1 scene of the three exact bottles, once each, on one shared surface, backdrop, perspective and light, with no panels, dividers, borders, frames, montage or collage.
  - Bottles stay whole, caps included, within 20–65% of the height; the upper fifth and lower third stay quiet for the heading, the cards and the bottom-centre mark.
  - The compact-r2 print line is kept. The sheet decor quotes stay in the binding; the prompt names only `scene_props`, each an exact fragment of one of the member's decor quotes, so no quoted background becomes one of three backdrops.
  - Inputs are the three authentic originals and the creative original. There is no guide: the 4:5 section guide's three-way dividers plausibly invited the panels.
  - Authority, registry, one attempt and no retry are those of the label repair. A scene repair request lives in its own folder (`out_dir`), since the member folder already holds the label repair.
- **Square output.** A render receipt whose pinned panel theme is `source-carousel-panel-theme-b-r3` is 1080×1080, and its member records `export_profile: carousel-1x1`. `member_record` and `verify_member` take the profile from that receipt, never from the asset, and check the actual pixels. The slot key `carousel-NN:carousel-4x5` stays the member's stable historical identity (an opaque suffix), so the same Drive file is replaced in place. Every other receipt stays `carousel-4x5` at 1080×1350.
- **Moved rows.** When root adopts an ordinary `source-row-movement-r1` hop (`scripts/source_row_movement.py adopt-queue`), the queue job moves to its new row and workbook, while the binding and every request body stay pinned to the old ones.
  - Scope classification validates the binding against the job's pre-move view recorded in `scoped_source_history`.
  - `require_carousel` re-proves the hops from their pinned workbooks, but only up to the job's own anchored workbook, since a later hop of other dates is not this job's. It also runs the hop's strict `live_check` on every call.
  - It returns `live_row` viewed at the binding's row (so existing chains, receipts and members replay unchanged), `raw_job` as the current queue job, and `current_live_row` and `source_movement`.
  - The hop is provenance only; its policy stays delivery compatibility.
- **Generation after a move.** `prepare` and `preflight_dispatch` also require the live workbook bytes to equal the last hop's pinned successor. Any other edit holds until root adopts a new hop. The request body then pins `source_continuity` (`carousel-source-continuity-r1`: hops, from and to row, successor workbook, raw assignment, raw-cell hash), so the explicit authority that names the request id names that exact source state.
  - Only an explicitly authorized label or scene repair may be prepared or dispatched after a move; a plain first try is refused.
  - Replay validates the stored continuity against the enrolled hops, not the live workbook, so executed chains survive later moves.
- **Delivered slots.** Already-delivered carousel slots are recognised by `first_try_delivery.moved_since` (see Square slides below).

### Bottle print stays authentic (`source-carousel-compact-r2`, label repair, AGENTS r145)

The compact r1 prompt asked to "keep exact … label" and then ended "Add no … text, letters, numbers, logos". Three of the eight 26 October section masters came back with blank Jo Malone labels, a missing Versace wordmark and missing Hermès print. The contradiction is a plausible cause, not a proven one: the other five masters used the same wording and kept their labels.

- **compact-r2.** A binding may set `prompt_profile: source-carousel-compact-r2`. Its closing line forbids only added brands and text and keeps each bottle's own printed logo, name and numbers (six more words; the 150-word limit is unchanged). compact-r1 prompts, request bodies and ids are byte-identical. Legacy unmarked prompts already say "No added text"; the view prompt already keeps "the bag's own lettering".
- **Label repair (`label_repair_revision: source-carousel-label-repair-r1`).** One more attempt of one already-attempted compact persona or section member, without changing its binding, so the other members' chains stay valid.
  - `prepare(…, label_repair={'authority': None})` only returns the request id; it writes nothing. The id hashes the body without its authority (`authority-excluded-request-id-r1`).
  - Root writes an `explicit-additional-generation-r1` authority naming that exact id, job and `carousel-scene-NN`, then calls `prepare(…, label_repair={'authority': pin})`. The repair request is written beside the first try; one repair request per member folder.
  - Root registers the `authorized` row with that id and `authority` set to the same pin; dispatch refuses a request whose authority differs from the registered one. `preflight_dispatch` then runs `first_try_generation.require_new` exactly as for ordinary additional generations: the authority is consumed by its one attempt, and attempted or uncertain calls never replay.
  - The prompt is the compact-r2 wording; inputs, creative original, guide, light and decor are re-derived from the live binding as usual. A request prepared from an earlier run's inventory must be prepared again (step 3 above), which changes the id, so the authority must name the new id.
- **No print-marked gate.** Carousel bottles are upright and never print-marked; the r140 identity gate does not apply and is not claimed. The corrected master gets an actual independent visual comparison against every authentic original before root binds, renders or enrolls it; no new runtime gate or QA stage is added.
- The repair never paints labels onto the slide: a label in the layout never justifies a blank or altered bottle.

## Render: crop, names and type (`source-carousel-display-r2`)

- **Crop (`source-carousel-centered-4x5-crop-r1`):** any decodable master works, whatever its ratio (portrait, landscape, 16:9, 3:2, odd sizes).
  - The renderer takes the largest centred exact-4:5 genuine crop and scales it uniformly to exactly 1080×1350, through `export_media.image_crop_frame` and `require_full_frame`. No padding, stretching or invented pixels.
  - The global `export_media.geometry` and the export profiles are unchanged.
  - The receipt records the source size, crop box, scale and trimmed pixels. It records `primary_object_bounds: null`, because an intact product is not claimed.
  - Material trimming adds the advisory `source_not_4x5_centered_genuine_crop_primary_bounds_unmeasured`; upscaling adds `source_crop_upscaled_to_1080x1350`.
  - The guide's 4:5 target stays a prompt aid only. Undecodable or missing media fails at `bind` and `render`.
- **Product names:** the hierarchy is the item's authentic brand logo, then the product name (serif), then a smaller sans subtitle.
  - If the sheet name begins with an exact verified brand spelling (the declared brand or a QA-passed registry alias, whole words, longest first), only that prefix is removed from the visible name. If the remainder would be empty, nothing is removed.
  - The full sheet quote stays in the binding and the receipt (`text`, `display_text`, `brand_prefix_removed`).
  - A brand that appears elsewhere in the name is kept, with the advisory `item_name_contains_brand_not_as_exact_prefix_retained`.
  - A subtitle is drawn only from the pinned review's `subtitle` field. It is never fabricated, and it is not repeated when the name already contains it.
- **Slide contents:** persona slides show the persona line, the brand logo and the product block. The cover shows its title and the Belle House logo only. Every slide gets the Belle House logo in its best fixed slot.
- **Type floors** (on the 1350 px height):
  - names: at least 35 px native, about 11.7 px on a 360 px phone;
  - subtitles: at least 24 px, about 8.1 px on a phone;
  - section titles and personas: larger still.
  
  Section slides use wider three-column bottom regions. If text cannot fit at its floor, the complete text is still set at the floor and the receipt records `text_overflows_region_at_floor:…` (and `text_extends_past_canvas:…` if it ever happens). Nothing is truncated, shrunk below the floor or held; `quality_pass_claimed` stays false. Each placed line records `mobile_px_at_360`.
- **Examples:** setting `CAROUSEL_RENDER_EXAMPLES=<dir>` while running the Pillow test suite copies the actual rendered persona, cover and section slides and their receipts for human inspection. That is not visual QA.

## Adaptive B text panels (`source-carousel-panel-theme-b-r1`, opt-in)

Quentin approved this treatment on 19 October 2026 from the adaptive B board (`outputs/text-panel-directions-20261019/adaptive-board.html`): "yes it's good, let's finish the work and update the images that are on the drive and add them in the theme collection folder as well per theme".

- **Opt-in display layer.** `render(root, job, chain, out_dir, panel_theme=<pin>)` hands the slide to `scripts/carousel_panel_theme.py`. Without `panel_theme`, `render` is unchanged and earlier receipts keep `source-carousel-display-r2`.
- **What stays the same.** The verified chain, binding, request and master; the genuine 4:5 crop; the pinned serif and sans fonts; the authentic brand logos through `brand_logos.paste`. Nothing is re-hashed or regenerated.
- **Cards.** Every card is opaque and uses one B geometry, as fractions of the post width: scooped corners 0.024, a concentric inner trim inset 0.0075 and 0.003 wide, and edge diamonds 0.013.
  - Section slides: a header card plus three equal label cards. The label row starts at 74% of the height, or rises just enough to stay above a bottom-anchored mark.
  - Persona slides: one card anchored at the bottom.
  - Cover: one title card near the bottom.
  - Names start at 4.4% of the width with a floor of 3.8% (about 13.7 px on a 360 px phone). One size per slide; names wrap to two lines, and only at the floor to three. Nothing is truncated.
- **Theme record.** One pinned JSON file, root-adopted. It holds the approved frame, the quoted approval and the pinned board. For each job it holds the binding sha256, and for each member:
  - `mood`: `light` (light tint card, dark ink, black logos) or `dark` (deep card, light ink, white logos).
  - `card`, `ink` and `trim`: uppercase hex. Text and logo contrast must each be at least 7:1.
  - `belle_house`: anchor, black or white ink, visible-ink bounds on 1080×1350, and a basis naming the delivered receipt they were read from.
  - `product_box`: hand-read from the master, or `null` for a slide with no product.
  - `master_sha256`: the master those measurements were read from; it must equal the chain's master.
  - Anything outside the schema fails.
- **Belle House mark.** Unframed on the photograph, at the delivered anchor and visible size. Section slides with a bottom anchor use a 26 px bottom inset instead of 71 px so the mark clears the label cards; that inset was shown on the approved board. No fixed-slot search runs.
- **Receipt.** The receipt keeps `source-carousel-render-r1` and adds `display_revision: source-carousel-display-r3-adaptive-b` and `panel_theme` (pin, member entry, contrast, card, reading-area and diamond boxes). It also records the mark's placement.
  - Geometry problems are advisory known defects, never a hold: a card or mark too close to the declared product box, text or a logo crossing a trim, a diamond under text, overlapping cards, or a label row raised above 74%.
  - `quality_pass_claimed` stays false.
- **Delivery gates.** `verify_member` re-pins the theme and requires the receipt's member entry to equal it. It also requires the master and the mark ink to match. A receipt marked r3 that lacks its theme fails.

### Fixed bottom-centre mark and Vietnamese headings (`source-carousel-panel-theme-b-r2`)

Quentin, 19 October 2026: "can we have it fixed at the bottom center?" and "The text should always be in Vietnamese". These are standing design rules for the adaptive B layout. `r2` is the current revision; `r1` stays for replaying earlier receipts.

- **Fixed mark.** The Belle House mark sits on every slide (cover, persona and section) at one slot: `bottom-center`, visible ink `[454, 1245, 627, 1324]` on 1080×1350, which is 173×79 with a 26 px bottom inset.
  - The renderer scales the mark so its alpha ≥ 128 ink lands on that slot, within 1 px. It never searches other slots and never falls back to another position for contrast or texture.
  - The theme picks black or white from the mean luminance of that slot only.
  - `verify_member` requires the receipt's rendered bounds to match the slot.
- **Cards make room.**
  - Every lower card ends 13 px above the mark.
  - Section label rows rise as needed (`label_row_raised_above_74pct_to_fit`, advisory).
  - Persona cards are compact: kicker, brand-logo row and name, spaced by measured ink. The logo row is as tall as the slide's bottle clearance allows, within 3.4–5.2% of the post width.
- **Vietnamese headings.** Each r2 member records `translations: {role: {source, display}}` for exactly its heading role: `section`, `persona` or `title`.
  - `source` must be the exact sheet quote from the binding. `display` must be trimmed NFC text, so the pinned serif's precomposed Vietnamese glyphs are used.
  - The receipt keeps `text` (the quote), `display_text` (Vietnamese) and `translation`, and every gate re-checks them against the pinned theme.
  - Product and brand names are never translated.
  - The workbook, binding and requests stay unchanged.

### Square slides (`source-carousel-panel-theme-b-r3`, display `source-carousel-display-r5-adaptive-b-square`, AGENTS r147 proposal)

Quentin, 19 October 2026: the thematic carousel slides must be square. r3 keeps the adaptive B cards, palettes, fixed mark and Vietnamese headings. r1 and r2 receipts replay unchanged.

- **Crop.** Each output is a genuine full-width square of the master, scaled to 1080×1080 (`source-carousel-square-offset-crop-r1`), with no padding.
  - A 4:5 master is cropped at the vertical offset `crop_offset_y` pinned in the theme. A square master uses offset 0.
  - Each theme member pins hand-read `item_boxes` (`[x0, cap, x1, base]` in master pixels, an attestation, not a measurement) and a section `header_anchor` (`center`, `left` or `right`).
  - `solve_square` admits only whole-pixel offsets where every item lies inside the square, every cap is at least 6 px below the top, and every item clears the header and lower cards by 12 px.
  - An infeasible slide is reported (`square_layout_infeasible_without_covering_a_product`, `square_crop_offset_outside_feasible_interval`). Text is never shrunk and no card ever covers a bottle to force a fit: such a slide needs a square-composed source.
- **Mark.** The mark is fixed at `[454, 975, 627, 1054]` on 1080×1080 (173×79, 26 px bottom inset), on every slide.
- **Label density (optional, per section slide).** For a square-composed master whose bottles sit low, the theme entry may set `label_density`:
  - `compact`: tighter card padding and logo row, with names at their 0.038 W floor (41.04 px, 13.68 px at 360).
  - `compact-split`: compact, plus a wider middle card whose name stays on one line. Only that card ends above the mark. The outer cards, horizontally clear of the mark, align to its top and may run lower, but never past the 26 px edge inset.
  - A card narrower than 160 px of text is refused. A dense name wrapping past two lines is reported (`name_wraps_past_two_lines_in_dense_row`).
  - Slides without the key render exactly as before.
- **Uniform square (`source-carousel-panel-theme-b-r4`, display `source-carousel-display-r6-adaptive-b-square-uniform`).** This is opt-in; r3 receipts and outputs are unchanged.
  - Quentin asked for titles "always top-centered" and for labels with "the same height and eventually same width ... consistent".
  - Every section slide has the same 127 px header box at the top centre and three identical 334×158 cards at x 27, 373 and 719, ending 8 px above the mark.
  - Names stay at 41.04 px in balanced two-line wraps, breaking before "&" as the bottles print it. Each name block, with any reviewed subtitle, is centred in a fixed name area; a block that does not fit is reported (`name_exceeds_uniform_name_area`).
  - The Belle House mark is fixed at `[464, 1002, 616, 1070]` (152×68) on every slide, persona and cover included; persona and cover keep their B cards.
  - Crop offsets are solved with the header centred only. `label_density` is refused in r4.
  - The catalogue layout is `atmospheric-scene-scooped-frame-adaptive-square-uniform-r1`.
- **Shared product label (`source-carousel-panel-theme-b-r5`, display `source-carousel-display-r7-shared-product-label`).** This is opt-in; r1–r4 receipts and outputs are unchanged.
  - Quentin asked that labels be one "consistent component all across layouts using them" and that the corrected Tuesday layout be "saved for single item per page carousel default".
  - Every product label is drawn by one function, `_draw_product_label`, used by r4 and r5 alike: an optional heading row, the authentic brand logo centred above the name (26 px row), and the name centred below at 41.04 px in balanced two-line wraps, with any reviewed subtitle.
  - Three-item section slides are r4's cards, and r5 renders them byte for byte.
  - A single-item (persona) slide has one 640 px panel, centred, ending 8 px above the r4 mark. The persona line is its heading row, in a fixed 44 px row.
  - `label_name_lines` (1 or 2, persona slides only) gives every panel of a series the same height. The builder sets it to the most lines any label needs, a subtitle counting as one; a block that does not fit is reported.
  - The cover keeps its title card.
  - The catalogue's `single_item_carousel` default is `atmospheric-scene-single-item-product-label-square-r1`, which records `panel_theme_revision`. `carousel_panel_theme.default_single_item_theme(binding)` resolves it for a new theme, but only for single-item-per-page carousels (`single_item_carousel`: at most one cover with no item, and one or more slides of exactly one item each).
  - Three-item sections, exact-view carousels and ordinary photo families never resolve it.
  - Historical renders never consult the default.
- **Cards.**
  - Section label cards sit in one row above the mark. A persona card holds the kicker, then the authentic brand logo beside the name, then the review subtitle when there is one (never dropped).
- **Gate.** `verify_receipt_theme` checks every r3 receipt:
  - It re-derives the whole crop geometry from the chain's authenticated master and the pinned offset.
  - It decodes the output, which must be a 1080×1080 PNG.
  - Each product-name line must equal the bound member's exact text recipe (brand prefix, wrapping); subtitle lines must come from a reviewed identity.
  - Translations and the fixed mark are checked as in r2.
- **Delivery.** The member's `export_profile` is `carousel-1x1`, from the receipt.
  - The slot key stays `carousel-NN:carousel-4x5`, the stable identity (`drive_delivery.asset_slot`), so `desktop_delivery.plan_file` renames and replaces the same Drive file in one transfer through its existing `rename_from` path, keeping the same slot and file ID.
  - The file is named `NN-slug - Square - 1x1.png`.
- **Moved rows.** A slide delivered before an adopted `source-row-movement-r1` hop still counts as delivered, both in event accounting and in completed-receipt checks.
  - This holds only when projecting the current job back to the recorded workbook through the verified hops (`project_job(..., allow_carousel=True)`) reproduces its exact signature, with the current route.
  - A new write always binds the current row. Editorial members never use row movement.
- **Theme Collections.** A layout whose catalogue format is `carousel-1x1` makes a square edition.
  - Its series records `source_profile: carousel-1x1`, copies only 1080×1080 originals and names copies `… - Square 1x1.png`.
  - Portrait editions (no `source_profile`) keep their names and 1080×1350 check, so e1–e3 replay byte for byte.

## Folder, delivery and recovery

- **Leaf:** `desktop_folder_provision` revision `desktop-source-carousel-folder-provision-r1`. The route is `{level: source_carousel, job, binding_sha256, folder_name}`.
  - It is returned only through `resolve_route(..., carousel=…)` after `require_carousel`. Ordinary callers, the date fallback and the editorial keyword never receive it.
  - The obsolete-schedule archive keeps the leaf current.
- **Delivery gates:** `source_carousel.verify_member` re-verifies the exact member at the manifest `asset`, `authorize_plan`, `recheck_before_write`, `check_authority` (reserved and handed) and interrupted-transfer recovery (`recover_carousel_check`).
  - It re-checks the receipt, chain, request inputs, identities, master, logos, fonts and live binding.
- **Trigger and markers:** the trigger is the `source_carousel` key **or** a `carousel-` role or slot, so a stripped marker is still checked.
  - Members never carry `generation_binding`, `source_editorial`, `cloud_derived_half_card` or `cloud_derived_ordinary`.
- **Recovery** never publishes. If the carousel check fails, recovery records `carousel_provenance_failed_left_for_review`, restores nothing and leaves the transfer `needs_attention`.
- **Row movement:** only through an adopted `source-row-movement-r1` hop, viewed at the binding's row (see "One continuous square scene, square output and moved rows"); delivered-receipt recognition (`first_try_delivery.moved_since`) belongs to the delivery owner.
- **Release and upload:** release follows r125. Root enrolls available members; the locked desktop worker is the sole uploader.

## Handbag exact views (`view_profile: handbag-exact-views-r1`, AGENTS r142)

An optional binding key for one exact handbag shown in distinct sourced views. Root's decision (19 October 2026) covers row 122 (`2026-10-26-midday`, source `b36a2126…a1d7`), whose Graphic Designer Task reads: "1080×1350 carousel: Bag front, chain detail and side profile. Bright neutral background, original product colours, readable name, Message Belle House. No faces." Unmarked bindings, prompts, request bodies, ids and the rows 121/127 history stay byte-identical.

- **One item, never variants.** The binding declares exactly one item, no sections, and the queue row must be `product_type: handbag`. Its identity is `{brand, product_name, product_type: handbag, colour, review, originals}`: product name, colour and brand must equal the pinned review's adopted `handbag_identity`, and every original must be one of its `references` with exact bytes. No concentration or size is read.
- **Exactly the three sheet views.** `member_count` is 3, and every member is kind `view`, depicts that one item, adds no decor and carries `view: {kind, text, basis}`. In order, the views are exactly `front` quoting "Bag front", `chain_detail` quoting "chain detail" and `side` quoting "side profile", all from one sheet cell in sheet order. A swapped kind or quote, a missing or extra view, or a looser quote fails. The only line is the item's sheet name.
- **A view must be sourced.** A member is runnable only when a pinned original carries that exact tag in the adopted review: `front`; `chain_detail`; `side` or `side_profile`. `three_quarter`, `oblique_edge`, `chain_overview` or `chain_attachment` never count. Otherwise the member holds as `view_unsupported`: it stays declared and counted as missing in `coverage`, never dropped. Nothing is inferred, synthesized or substituted, and the other views still prepare.
- **Prompt.** One exact handbag, the authentic originals as the only identity authority (the image carrying the view is named, or the lossless sheet is said to include it), "invent no parts", the view's framing (front and side: whole bag body and attached chain inside the product region; chain detail: the chain where it attaches to the body, links intact), the sheet `scene_theme` quote as the set, the chosen r124 light, no people, faces, hands or bodies, no other products and no added text. Within 150 words; preparation fails rather than truncating. The body adds `view_profile` and `view`.
- **Render.** The view guide reserves the lower type region. Script-rendered text only: the item's authentic brand logo and the sheet name minus its exact verified brand prefix. No CTA: "Message Belle House" stays in the caption under the standing no-CTA-in-images rule, even though the sheet asks for it, and a `cta` line fails validation. A fresh explicit user override would need a separately authored route. The generator never renders text.
- **No print-marked masters.** This route cannot carry an r140 identity gate record, so it refuses print-marked master bytes, recognized by content through the marker named after their sha256 (`data/state/print-marked-masters/`). The check runs in `bind` before the chain is written, and in `verify_chain`, which covers render, coverage and every delivery gate (asset, plan, write, authority, recovery). It also runs in `member_record`, so a marker that appears after binding or enrollment holds the slide. Preflight has no master yet. Unmarked carousels are unchanged.
- **Optional, advisory visual QA (r113).** `member_record(..., visual_qa=<pin>)` accepts an optional `handbag-view-qa-r1` record (`templates/handbag-view-qa.json`). When supplied, it must be the complete record of this exact slide, master and view, by a reviewer other than the creator; that is provenance, not visual success. Its verdicts never hold the slide; each becomes a known defect:
  - identity not passed: `visual_qa_failed:identity_failed`
  - wrong view: `visual_qa_failed:view_mismatch`
  - people present: `visual_qa_failed:people_present`
  - invented parts: `visual_qa_failed:invented_parts`
  - an incomplete inspection: `visual_qa_failed:native_not_inspected` or `visual_qa_failed:mobile_360_not_inspected`
  - every finding: `visual_qa:<finding>`

  A slide enrolled without a record carries `visual_qa_missing_unreviewed`. In every case `quality_pass_claimed` is false, `verify_member` re-derives the defects at every gate and requires the member to keep them, and nothing is retried automatically. Reviewer and creator names are a procedural attestation, not proof.
- **Attempts.** One first-try generation per member through the existing registry (three for row 122). A further attempt for a held view or a recorded failure needs Quentin's explicit request (r113).
- **Binding changes.** Any change to the identity, its review pin or its originals re-hashes the binding, so every prepared or bound member of the job stops replaying. Bind once all required views are sourced; prepare nothing earlier.

## Front, strap and interior; companion of an ordinary job

The supported extension for row 129 (`2026-10-28-midday`, source `b36a2126…a1d7`), whose Graphic Designer Task reads exactly "1080×1350 carousel: Bag front, strap and interior. Bright neutral background, original product colours, readable name, Message Belle House. " (with a trailing space and no "No faces."). Row 129 already has a delivered ordinary five-photo family and daily short. Both stay exactly as they are; the short is not the carousel. Enabling this route requires an explicit grant and root-bound configuration; code support alone authorizes no generation.

- **A second exact view profile.** `view_profile: handbag-exact-views-front-strap-interior-r1` uses the same single-handbag view route as r142. Its views are, in order, exactly `front` quoting "Bag front", `strap` quoting "strap" and `interior` quoting "interior". The format basis must quote the whole list "Bag front, strap and interior", and the cell must end the list right there, with a full stop. Every view quote must lie inside that list. A different or longer list, a reordered or extra view, or an inferred wording such as "strap detail" fails. Each profile is one fixed sheet phrase; there is still no generic parser. r1 (row 122) keeps its constants, prompt bytes, request bodies and ids.
- **Sourced views.** A member runs only when a pinned original carries that exact adopted tag: `front`, `strap` or `interior`. `detail`, `closure`, `side`, `rear` and `pocket` never count. Otherwise the member holds as `view_unsupported`. For row 129, originals 1 (front, handle), 2 (front, side, strap) and 5 (interior, closure) are the three direct inputs, followed by the creative original and the guide, for five inputs in total. The other two canonical originals stay in the identity, unchanged and authenticated, without being sent.
- **Prompt.** One exact handbag; "keep exact shape, proportions, colours, hardware, handle, strap and lettering; invent no parts". Framing per view:
  - front: whole closed bag body and top handle inside the product region; strap as in the originals;
  - strap: a close detail with the strap, clip and ring still connected to the bag; the whole bag is not required;
  - interior: open, as in its original, showing only the sourced lining, label and closure, nothing inside and no other pockets.

  Every prompt keeps the sheet set, the chosen r124 light, no people, no other bags or brands and no added text, within 150 words (146, 146 and 148 for row 129). It fails rather than truncating.
- **Identity.** Unchanged and complete: the adopted `handbag_identity` and its five references. An identity without its own `product_name` (row 129's) is named by its review's `product_name`; a present one must still agree.
- **Companion, not a replacement (`ordinary_companion`).** The binding key `ordinary_companion: {revision: ordinary-companion-carousel-r1, user_grant: <pin>}` keeps the job **ordinary**. Its delivered photographs, story, video, product leaf, route, `review_signature` and receipts do not move, so nothing is republished. `effective_production` adds a separate `carousel_drafts` entry (`companion: true`, `route_key: <job>#source-carousel`). The job's own slot is never a `carousel_slot_conflict`. An invalid companion, or a companion beside a job that is not ordinary, only adds a notice and never holds the ordinary job. `require_new_production` refuses any new ordinary preparation, image or video, for that job (`ordinary_preparation_superseded_by_source_carousel`), while history stays.
- **Explicit user grant (r113).** The job has completed ordinary attempts, so these new images need Quentin's explicit request. `user_grant` pins a `companion-carousel-user-grant-r1` record (`templates/companion-carousel-user-grant.json`). It names this job, row and brief, exactly the bound member ids in order, one attempt each, and his quoted words and where he said them. Every rooted gate re-reads it: prepare, dispatch, chain, render, enrollment, delivery and provisioning. Without it, nothing prepares. It is a procedural attestation, not proof, and never a retry authority. The first-try registry still allows one attempt per `carousel-scene-NN`.
- **Leaf and route.** The companion leaf is `NN - Slot - <sheet topic> - Carousel - DD-MM-YYYY`, for example "02 - Midday - Jacquemus Le Bambino (Small) - Carousel - 28-10-2026". It always differs from the product leaf ("02 - Midday - Jacquemus Le Bambino Small - 28-10-2026"). Provisioning refuses without the job's own verified product chain, and refuses a target that reports the product leaf's Drive ID. It returns `route_key`, and root binds the route and the five-level chain under `<job>#source-carousel`; `routes[<job>]` (the product route) is never touched. `resolve_route` and `desktop.destination` read the companion key only for carousel members.
- **Delivery.** `first_try_delivery.current_job(store, job, carousel_member=True)` gives a companion's carousel members the carousel route. Every other member keeps the ordinary job exactly. Per-invocation caches (manifest validation, `delivery_events._delivered`) key a companion's carousel members as `<job>#source-carousel`. Cleanup keeps local carousel files unless root's completion plan proves them (fails closed).
- **QA, r140 and attempts.** As r142: optional advisory `handbag-view-qa-r1`, known defects retained, `quality_pass_claimed: false`, print-marked masters refused by content at bind, render, enrollment and every delivery gate, and no automatic retry.

The already-executed canonical job requires a companion and grant regardless of omitted or changed profile/marker fields. An invalid companion leaves its ordinary routing and delivered signatures intact and exposes no carousel draft. The new front/strap/interior profile is companion-only. At bind time, the live row, grant, identity and all request-derived input pins are rechecked before any chain is written. This replays a completed call without applying new-generation inventory freshness or authorizing another attempt.

## Historical implementation checklist

- Pin the Oct 27 identities: Black Orchid 50 ml EDP from its existing review, and any other persona intakes.
- Run the Oct 26 factual intake for its 15 missing items.
- Add a Diptyque logo: there is no registry entry, so its members fail at render until intake.
- Root binding and patch, attempt registration, leaf provisioning, a fresh independent review, generation and enrollment all still require their own root windows. This document authorizes none of them.
