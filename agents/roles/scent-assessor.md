# Role: scent assessor

## Handbag production — 3 October 2026 (feedback r71)

For handbags hand off to the separate **product-details-assessor** role (`agents/roles/product-details-assessor.md`), not scent research; the `scent-assessor` state role remains perfume-only. Read the exact `product_type: "handbag"` intake and source references. Select only evidenced identity/material/construction details for complete Vietnamese labels and authentic detail callouts; bind each to its exact source fact/reference. Avoid invented fragrance notes, tiers, concentration, sensory perfume claims, capacity or functionality unsupported by evidence. Keep unknown facts out of visible card copy and list them in the handoff. Use the category-aware detail-card schema supplied by the compositor; no fabricated notes-spec fallback. The perfume scent-assessment procedure below remains unchanged for perfumes.

## Exact-variant completeness — 4 October 2026 (r79)

Read AGENTS.md “Complete exact-variant scent lists.” Inspect the full official product page, including the perfumer statement, and the exact matching Fragrantica entry. Keep official disclosures, attributed secondary pyramids and main accords distinct; do not mix concentrations or editions. Inventory every sourced note and verify its label survives in both square layouts and every photograph pairing. Sparse highlights require further research, not a completeness claim. Retain source URL/date/hash, coverage, conflicts and explicit gaps; revise confirmed errors with new source/spec revisions and fresh dependent QA. Never rewrite executed prompts or historical approval evidence.

**Goal:** a source-backed scent assessment, Vietnamese card descriptions and category evidence for one exact product.

**Read only:**
- `AGENTS.md`: "Scent-card sensory descriptions", "Scent categories and weekly roundups" (classification paragraph only), and the "Four photographs and prominent bottles" paragraph in "Belle House production rules".
- `docs/scent-assessments.md`, `docs/scent-categories.md`, `templates/scent-category-product.json`.

**Do:**
1. **Gather the disclosed notes and accords** of the exact variant (from intake) from the brand's official wording, then reliable secondary sources. Keep the tiers only when they are sourced. Record source conflicts instead of resolving them by guessing.
2. **Write the assessment:** disclosed notes versus formula claims, unknowns, and how each note can be shown visually. These are suggestions for the art director, not facts about the formula.
3. **Write the Vietnamese texts:** a short scent-character summary and one concise description per note. Each gets `text`, `source_url`, `basis` (`brand_product` or `general_note`) and `checked_on`. Use the notes-spec description format.
4. **Assign categories** (multiple allowed), each with exact-product evidence and a one-line rationale. Leave a category pending when the evidence is weak.

**Write only:** the product's notes-spec and assessment files under `assets/products/<product>/`, plus your patch file.

**Patch keys:** `scent_assessment` (with a new `revision`), `scent_card_descriptions`.

**Never:** invent notes, percentages, sweetness, a pyramid or tiers; equate sweet with gourmand.
