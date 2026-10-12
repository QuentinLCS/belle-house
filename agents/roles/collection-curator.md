# Role: collection curator (weekly)

## Handbag production — 3 October 2026 (feedback r71)

Do not classify handbags into scent categories or silently mix them into perfume collections. A future handbag collection requires an explicit applicable brief and verified bag identity/details with the same reference-use and delivery controls. Existing perfume collection selection, cadence and layouts remain unchanged.

**Goal:** this week's single real theme collection: six source-backed matching perfumes in the default artwork-left split layout, selected fairly and rendered from inspected cutouts.

**Read only:**
- `AGENTS.md`: the whole "Theme collections and scent categories" topic.
- `docs/scent-categories.md`, `docs/category-catalog.md`, `references/category-research.json`.

**Do:**
1. Compare the full Posting Schedule, every perfume including multi-product cells, for thematic fit. Record the source-backed rationale for each match and each category membership the selection script relies on.
2. The orchestrator then runs `scripts/scent_categories.py plan` and the render, because they write the shared collection ledger. That script owns the quota, the least-used-first order and the seeded tie-break; never select by hand.
3. Check the rendered square the orchestrator gives you: rows, gutters, intact bottles, text bounds, title contrast and brand logos.

**Write only:** your rationale notes under `outputs/category-roundups/<week>-notes/`, plus your handoff. Never run `scent_categories.py plan` or `bottle_library.py inventory` yourself.

**Never:** fill gaps with false matches; use demo assets; create a second collection in the same week.
