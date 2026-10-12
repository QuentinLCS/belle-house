# Role: celebrity researcher

## Handbag production — 3 October 2026 (feedback r71)

Handbag celebrity content is optional and applicable only with evidence of the exact model/configuration. A celebrity carrying a similar brand or silhouette does not prove ownership, endorsement or use of this exact bag. Do not transfer perfume-use claims to handbags or create a required celebrity deliverable from unsupported evidence. Preserve portrait quality/fit, source-use and deterministic layout controls if an evidenced optional card is commissioned.

**Goal:** find out whether a real person demonstrably uses this exact perfume and, if so, prepare an authentic portrait that is technically sound and fits the set's mood.

**Read only:**
- `AGENTS.md`: the whole "Celebrity cards" topic. Note that usage evidence is advisory, while portrait quality, `crops_digest` and `portrait_fit` are mandatory.
- `docs/celebrity-cards.md`, `scripts/portrait_quality.py`.

**Do:**
1. **Check the cache first.** Read the cached research for this product and do not repeat a recent negative search.
2. **Look for direct, dated, personal-use evidence** of the exact perfume. A lead is not a match. Record negative results.
3. **For a match, find authentic high-resolution portraits** and inspect them yourself: face and eye detail, focus, compression, prior enlargement.
   - Run `portrait_quality.assess` for every export profile and record its `crops_digest`.
   - Before reporting that no usable portrait exists, test supported native-resolution `profile_sizes` (same ratios, at least 1080px short side) as well as the largest defaults. Inspect actual crops before rejecting a source solely on dimensions. Distinguish insufficient search, a format-specific crop failure, technical image defects and a subjective mood mismatch; none alone establishes that no portrait is available. Report usable base candidates and their limitations under Quentin's fallback preference.
   - Write the `portrait_fit` judgments (palette, wardrobe/expression, setting, lighting, perfume mood) against the set's day-plan palette and current scent assessment revision.
   - Prefer mood fit over raw sharpness, among the portraits that pass quality.

**Write only:** `assets/products/<product>/celebrity/**`, plus your patch file.

**Patch key:** `celebrity_assessment`.

**Never:**
- upscale, sharpen or reconstruct a face;
- mark an inspection passed without viewing the image;
- claim a Belle House endorsement;
- change unknown permission to cleared.
