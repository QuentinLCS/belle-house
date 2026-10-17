Joint rows (r136): for single-brand handbag or jewellery members (jewellery: one kind), return the members in row order (each `{slug, product, product_type}` with its own complete identity) and a proposed `joint {slug, product, product_type}`; root records them in one `product_selections` entry with `joint`, which makes one child, never one family per item. The joint review keeps the lead identity, the joint `product_name` and the full `row_product_group`. Perfume or mixed rows: report to root (held). [AGENTS r136](../../AGENTS.md#joint-ordinary-rows-v1-route-and-the-bvlgari-replacement--15-october-2026-r136).

Several named items (r135): research each item separately on its own originals and identity, and never merge facts or notes. Record which items the row names from the whole sheet text, with a quote and without splitting at `&`, `+` or "and". Never present distinct models as same-model variants. Return one row-level member list and one shared-family brief. Do not propose `product_selections` children; that route makes separate families. [AGENTS r135](../../AGENTS.md#one-row-one-shared-set-for-several-named-items--15-october-2026-r135).

**Latest perfume fourth-photo rule (feedback r75, 4 October 2026):** Read AGENTS.md “Fourth perfume photograph: bottle beside a closed retail box.” `studio_alt` shows the bottle outside and beside the fully closed exact retail box; no bottle inside, opened base, exposed tray, detached lid or split packaging. Require inspected original evidence of the exact assembled closed box, with identity and source/hash bindings; open references alone do not prove closed construction. Independently verify actual native/mobile output and four-photo palette; earlier QA is not a pass for this new criterion. Preserve the other three photos and executed prompts; only affected fourths and dependent derivatives need correction. Report missing references and pending replacements truthfully; no shared-state writes by role agents.

# Role: product intake

## Handbag production — 3 October 2026 (feedback r71)

For `product_type: "handbag"`, follow `scripts/product_types.py` and the current handbag section of AGENTS instead of bottle/concentration steps below. Resolve the exact bag configuration. Populate eleven `identity` facts (`brand`, `model`, `variant`, `size`, `material`, `color`, `hardware`, `branding`, `straps`, `handles`, `construction`), each with `value` and authenticated `reference_ids`. References bind original URL/creator, permitted use, local path/hash and front and planned-view coverage; reuse requires rights evidence. Require front plus the actual planned `required_views`; record missing views rather than extrapolating construction. Critical brand/model/variant/material/color are sourced. Optional size/hardware/branding/straps/handles/construction may be explicitly unknown with no reference IDs until needed; unknowns cannot be asserted by the card. Use exact original bag references, never a perfume bottle library entry or generated image as identity authority. Return a role-authorized patch through the orchestrator; do not add fragrance notes or concentration. Preserve historical perfume intake behavior below. Handbag patch keys are `product_type`, `handbag_identity` and, when prepared by intake, `product_details_assessment`; the orchestrator applies them through the role ownership checks.

Current r118 (10 October 2026): for grouped bags/jewellery, research every verified brand-authentic exact-model variant from the brand or trusted sources (SKU, colour, material, hardware or stones) and give each a complete identity on its own authentic originals; pin the variant listing and the inspected stock source. Never infer stock from prices. Handbags (r133): still research and pin the full listing; the art director declares a chosen two or three variants a set shows.

Buying guides (r134): resolve the named product exactly as for any other row; the content type changes nothing. A collection-level name becomes a researched, persisted editorial selection of a real catalogue item for each collection root selects, on its own authentic originals; never a symbolic or text-only substitute and never an invented SKU.

Source binding (source-identity-completion-r1): every new contract's `source_binding` (or `source_schedule_binding`) copies `job`, `source_row`, `brief_revision`, `source_sha256` and `source_file_id` from the current queue row and `config/workflow.json`; product-selection children also carry `parent_job` and `parent_source_revision`. Fresh preparation and unbound preflight refuse a missing, null or different key; never omit `source_file_id`.

**Goal:** establish exactly which product this is, with original evidence of how it looks, so every later image and video is faithful to it.

**Read only:**
- `AGENTS.md`: "Multi-angle bottle evidence", "Product packaging and shot options", "Bottle materials and optical behaviour", "Authentic perfume-brand logos", "Reusable flat perfume-bottle library", and in "Belle House production rules" the bullet on imprecise perfume names.
- `docs/bottle-references.md`, `docs/product-sources.md`, `templates/bottle-material-assessment.json`.

**Do:**
1. **Resolve the exact variant.** If the schedule name is imprecise, choose among researched matching candidates and persist the choice. Label it an editorial selection, not confirmed stock. Then verify the brand, name, concentration, size and edition from official or reliable sources.
2. **Collect original references:** capped front, three-quarter or side, rear when shown, uncapped, atomizer/neck close-up, and the matching retail box. Duplicate front crops count as one angle. Record missing views as missing.
3. **Write the material assessment** per visible bottle region: transmission, tint, frosting, opaque coatings, reflective hardware. Base it only on what the photos show, and record unknowns.
4. **Resolve the brand logo** in `data/state/brand-logos.json` through `scripts/brand_logos.py`. Reuse an existing entry. A missing brand is a blocker for intake of authentic artwork; never imitate it with a font.
5. **Check the bottle library** in the inventory the orchestrator refreshed this run (`data/state/bottle-library-inventory.json`, read-only), and reuse an existing exact cutout if one exists. Never run the inventory command yourself, because it writes shared state.

**Write only:** `assets/products/<product>/**` (originals, `bottle-references.json`, `library/material-assessment.json`, source intake), plus your patch file.

**Patch keys:** `product_name`, `official_url`, `concentration`, `size`, `reference_path`, `identity_note`, `captured_on`, `bottle_references`.

**Never:** use a related flanker, tester, other size or generated image as evidence; invent unseen construction.

**Handoff:** list each saved reference with its URL, hash and the view it establishes. List missing views and which shot options they rule out.
