> Current selection rule: Quentin allows random selection among researched variants matching imprecise names. Persist that editorial choice; no source comments. Official campaigns and original creator portfolios first for creative media (docs/reference-sources.md), official pages for selected product identity and scent facts. Follow docs/workflow.md if older clarification wording below conflicts.

# Automatic source acquisition and fidelity review

Confirmed by Quentin on 27 September 2026. Source assets autonomously; do not ask him to perform routine brand/packshot research. Keep evidence in ignored local assets/data directories; commit only code, methodology and source links that are appropriate for the private project.

## Acquisition

1. Read the current Posting Schedule row and existing local mappings. Resolve the exact fragrance and concentration before choosing a bottle. For ambiguity, research name/brand-matching candidates, choose randomly once and persist an editorial choice; do not claim confirmed shop stock or ask through comments.
2. Prefer the manufacturer's product page. Select the intended size, and verify visible product title, concentration and bottle. Do not confuse a linked flanker, newer edition or similarly named Esprit/Extrait with the scheduled product.
3. Save the official URL, captured date, selected size, genuine browser screenshot and highest-resolution original bottle image exposed on that page. Record original image URL, local hash/dimensions and allowed use. A screenshot is evidence, not a reconstruction. A manufacturer's listing does not by itself establish image reuse rights or the store's exact stock packaging.
4. Obtain the clearest authentic Belle House logo from its own Facebook/Drive assets. Preserve the original pixels; no generated logo redraw. A raster source can support small overlays but is not a vector master.
5. Cache by product identity, URL and asset hash. Reuse unchanged evidence; refresh when a variant, packaging discrepancy or source change requires it. Public page research can use a browser; recurring Google source acquisition remains connector/API-only; all source comments/reply polling remain cancelled.

## Review evidence

Every candidate review includes the exact original bottle photograph next to the generated candidate, plus the official page screenshot, source link, concentration/size, source timestamp and candidate version/hash. Inspect silhouette, proportions, cap, label wording, typography/layout, liquid and glass color. Show unresolved stock/packaging differences explicitly. Quentin can confirm the real shop product in the same review rather than sourcing everything in advance.

Keep `identity_status`, `stock_match_status`, creative-direction approval and final delivery approval separate. A technical check is not human approval. The source side never gets replaced with a generated look-alike. Final export approval binds to its hash and verified destination.

`scripts/build_review.py` builds a self-contained HTML review from an ignored JSON manifest. It embeds local images, computes hashes/dimensions and displays an explicit empty state before generation. It has no approve/upload action. Manifest fields: `captured_on`, `posting_slot`, `product` (name, concentration, size, identity_status, stock_match_status, official_url, reference_path, screenshot_path), `logo` (path, source_url), optional `generated` (path, version), `identity_checks`, `open_points`, `direction`.

```sh
python3 scripts/build_review.py data/state/bois-dargent-review.json --output outputs/reviews/bois-dargent-source-review.html
```

## Pilot evidence acquired

- [Dior Bois d'Argent](https://www.dior.com/en_int/beauty/products/bois-dargent-Y0959160.html): the official Eau de Parfum page with 200 mL selected. 200 mL also appears in the schedule; the other scheduled size, 75 mL, was not established on that page. Use the verified 200 mL as the pilot reference candidate and confirm actual stock packaging at review. Do not silently map 75 mL to another size.
- Local manufacturer originals: `assets/products/bois-dargent/official-front.jpg` (2000 × 2998), `official-alternate.jpg` (2000 × 3000). Provenance is in `source-download.json`.
- Official screenshot: `assets/evidence/dior-bois-dargent-200ml-official.jpg`.
- [Belle House profile photo](https://www.facebook.com/photo/?fbid=122104676295464999&set=a.122102659743464999): `assets/brand/belle-house-facebook-original.jpg`, 1254 × 1254. Page evidence: `assets/evidence/belle-house-logo-facebook.jpg`.
- Local review manifest and self-contained HTML are prepared. This is historical source acquisition; several hero drafts now exist in the active dashboard manifest. No finished set or style is approved.

### User-supplied logo update

Quentin subsequently supplied `Downloads/logo.JPG` as the brand logo. The unchanged project copy is `assets/brand/belle-house-logo-master.jpg` (1254 × 1254 JPEG). Use it for images and videos; retain the earlier Facebook file only as provenance/reference. Both have the same pixel dimensions, so no resolution increase is claimed. The review now identifies the local supplied source rather than attributing it to Facebook.
