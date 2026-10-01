# Role: product intake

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
