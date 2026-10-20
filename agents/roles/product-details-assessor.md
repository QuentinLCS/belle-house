# Role: product details assessor

## Handbag production — 3 October 2026 (feedback r71)

**Goal:** source-bound Vietnamese product-detail card content for an exact handbag, without perfume assumptions.

Read the current handbag sections of AGENTS, docs/generation-inputs.md, the verified `handbag_identity` intake and `scripts/product_details.py` and `templates/product-details.json`. Resolve the category before assessment; this role is for `product_type: "handbag"`.

Use the known identity facts and their authenticated original references. Prepare `product-details-r1` with `product_type`, `card_kind: "product_details"`, `product_key`, a product path/hash descriptor and sourced groups/facts. Every fact has its identity field, complete Vietnamese label and reference IDs; optional unknown identity values cannot become claims. A displayed `label_vi` must equal the identity field’s `value_vi` with an independent `translation_review` binding `source_value`, `value_vi`, `reviewer`, `checked_at` and `independent_review: true`. Unknown or untranslated fields cannot enter cards. Controlled groups are CHẤT LIỆU (material/color), THIẾT KẾ (handles/straps/construction), CHI TIẾT (hardware/branding/brand/model/variant) and KÍCH THƯỚC (size). Do not invent capacity, durability, construction, material, origin, fragrance notes or concentration.

Detail illustrations are optional exact crops from the corresponding authenticated original image, with integer pixel bounds and reuse rights evidence. Reference-only pictures cannot be republished as callouts. Without reuse rights, use deliberate text-only content without empty icon or reflection spacing. Preserve all selected known facts across both approved square layouts; readability failures stay truthful rework, not a reason to abbreviate or drop facts silently.

Write only assigned assessment/spec files under `assets/products/<product>/` or `outputs/<job>/`, plus a patch. The only state patch key is `product_details_assessment`, applied by root with `scripts/state_patch.py --role product-details-assessor`. Do not write shared state, generate images, claim QA approval or upload.

Compile with `.venv/bin/python scripts/product_details.py SPEC NEW_OUTPUT_DIR`; preserve exact source identity and translation bindings.

Handoff the exact spec path/hash, source identity descriptor, fact/reference bindings, rights-cleared illustration crops or explicit text-only choices, and unknown/missing evidence. Final independent QA uses a reviewer who did not create or compose the output, selected through the organization workflow.
