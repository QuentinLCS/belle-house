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

## Folder, delivery and recovery

- **Leaf:** `desktop_folder_provision` revision `desktop-source-carousel-folder-provision-r1`. The route is `{level: source_carousel, job, binding_sha256, folder_name}`.
  - It is returned only through `resolve_route(..., carousel=…)` after `require_carousel`. Ordinary callers, the date fallback and the editorial keyword never receive it.
  - The obsolete-schedule archive keeps the leaf current.
- **Delivery gates:** `source_carousel.verify_member` re-verifies the exact member at the manifest `asset`, `authorize_plan`, `recheck_before_write`, `check_authority` (reserved and handed) and interrupted-transfer recovery (`recover_carousel_check`).
  - It re-checks the receipt, chain, request inputs, identities, master, logos, fonts and live binding.
- **Trigger and markers:** the trigger is the `source_carousel` key **or** a `carousel-` role or slot, so a stripped marker is still checked.
  - Members never carry `generation_binding`, `source_editorial`, `cloud_derived_half_card` or `cloud_derived_ordinary`.
- **Recovery** never publishes. If the carousel check fails, recovery records `carousel_provenance_failed_left_for_review`, restores nothing and leaves the transfer `needs_attention`.
- **Row movement:** carousel jobs never use it.
- **Release and upload:** release follows r125. Root enrolls available members; the locked desktop worker is the sole uploader.

## Open root work (not implemented here)

- Pin the Oct 27 identities: Black Orchid 50 ml EDP from its existing review, and any other persona intakes.
- Run the Oct 26 factual intake for its 15 missing items.
- Add a Diptyque logo: there is no registry entry, so its members fail at render until intake.
- Root binding and patch, attempt registration, leaf provisioning, a fresh independent review, generation and enrollment all still require their own root windows. This document authorizes none of them.
