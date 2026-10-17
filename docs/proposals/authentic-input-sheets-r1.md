# Authentic input sheets for grouped bags/jewellery (r120)

**Status: authorized as a routine workflow fix for groups of all verified variants; no separate board approval.** For marked grouped roles only it supersedes AGENTS r118's direct-originals and no-mosaic clause (AGENTS r120). Nothing here authorizes generation, retry, upload or a shared-state write; the rejected NIKI request is never retried automatically.

## Why

The built-in imagegen tool rejected the NIKI grouped bag request `img-2026-10-12-midday-studio_fifth-cd9cb94561c4` before submission: `referenced_image_paths must contain at most 5 paths`. It carried ten authentic originals (nine exact-model variants; the first has front and back), the creative original and the guide. Its receipt keeps `tool_rejected`, call count 1; r113 forbids an automatic retry.

## Marked grouped roles only

- Contract marker: `input_sheets: {revision: authentic-input-sheets-r1, manifest: {path, sha256}}`, path relative to the contract (`templates/input-sheets.json`). Accepted only on a grouped role of a `variant_group` bag/jewellery contract whose direct inputs exceed five.
- `product_inputs`, `variant_group` and every identity/authenticity check are unchanged and still run first.
- Model inputs: at most three sheets, then the actual creative original, then the actual guide last (at most five).
- Prompt: r118's image-index line becomes per-variant `image.tile` groups (`1.1,1.2|1.3|…`); still at most 150 words. Focus roles and unmarked contracts keep their bytes.

## Staging (the only writer)

`python scripts/input_sheets.py stage <contract> [--out DIR]` writes `sheet-1..k.png` and `manifest.json` into a new folder (default `<contract dir>/input-sheets/<job>-<role>-<group sha12>/`; refused if it exists) and prints the marker to add to the contract. `python scripts/input_sheets.py verify <contract>` re-checks read-only.

- Originals: the shown variants' references in variant order, de-duplicated by path and sha256; exactly the list `variant_group.check_sources` requires of `product_inputs`.
- Partition: at most three contiguous chunks in variant order, never across an ICC profile change (untagged is its own profile). Each same-profile run gets a sheet; a spare sheet splits the earliest largest run only while that shrinks the largest sheet, as evenly as possible, earlier chunks larger. One profile keeps the min(3, n) split (NIKI 4/3/3, LOVE 2/2/1); Hobo A,A,A,B,B,B is 3/3; untagged, untagged, ICC, untagged is 2/1/1.
- Layout: row-major near-square grid per sheet, 32 px margin and gap, opaque neutral grey `#808080`, each original at its cell's top-left.
- Pixels: each original's decoded RGBA pixels pasted without a mask; no resize, crop, recolour, rotation, text or overlay. PNG, RGBA; each sheet carries its run's ICC profile.
- Refused, never converted or resampled: multi-frame or non-1/L/LA/P/RGB/RGBA originals (e.g. CMYK), EXIF orientation other than 1, more than three contiguous ICC profile runs.

Manifest `authentic-input-sheets-manifest-r1`: `job`, `role`, `variant_group_sha256`, `layout`, `originals[{path, sha256, size, mode, icc_sha256}]`, `sheets[{index, path, sha256, size, tiles[{tile, original, sha256, box}]}]`.

## Verification (read-only)

Request build and every replay re-derive the manifest from the contract and the original bytes, re-render each canvas in memory, and require each decoded sheet to equal it exactly (every tile, margin and gap, alpha included) and the pinned manifest to equal the derivation. Nothing is written. Marked requests fall outside `request_verification_memo`'s finite field sets and always verify strictly. Sheet entries in `model_inputs` carry `input_sheet` and `tiles[{tile, sha256, box}]`; the body copies the marker, so only marked request ids change.

## Count gate

Fresh `prepare` and unbound `preflight` reject more than five model inputs with an actionable message; nothing is truncated or dropped and no call is made. Verified bound requests are exempt.

## AGENTS r120 text

> ## Authentic input sheets for large variant groups (r120)
>
> The built-in image tool accepts at most five reference images. A grouped bag/jewellery role whose direct inputs exceed five may opt in with `input_sheets` (`authentic-input-sheets-r1`; `scripts/input_sheets.py`): at most three deterministic sheets copying every authentic original at native pixels, then the creative original, then the guide. For marked roles only this supersedes r118's direct-originals and no-mosaic clause; no variant is dropped, and identity validation, palette, roles and the 150-word limit are unchanged. Preparation and unbound preflight reject more than five inputs; bound history is exempt. Unmarked contracts, prompts, requests and ids stay byte-identical. This authorizes no generation, retry or upload; the rejected NIKI request stays reconciled history.

## Single existing identity (authentic-input-sheets-identity-r1)

Root-authorized narrow extension (13 October 2026) for one bag/jewellery identity whose own required originals already exceed the limit; first case: Dior Core Earrings E4815WOMCY_D319, five authoritative 1600x2000 originals + creative + guide = 7. Grouped r1 above is unchanged.

- Opt-in only: `python scripts/input_sheets.py stage <contract> --identity`, then add the printed marker `input_sheets: {revision: authentic-input-sheets-identity-r1, manifest: {path, sha256}}`. Accepted only on an explicit `jewelry`/`handbag` contract without `variant_group` whose model-input `product_inputs` are exactly its identity's references in reference order; staging first authenticates the identity with `validate_product_identity`. The identity revision on a grouped contract, and r1 without a group, are refused.
- Contracts keep the complete adopted identity and every direct `product_inputs` pin (category validation and first-try delivery equality are unchanged); only request `model_inputs` carry sheets.
- Same partition, layout, native-pixel/alpha/ICC rules, refusals and five-input gate as r1. Manifest replaces `variant_group_sha256` with `identity_field` and `identity_sha256` (canonical JSON of the full identity), so any identity edit invalidates it.
- Prompt: no added line; the compiler already names the sheet inputs as the sole identity authority (as for r1 focus roles).
- Unmarked contracts, bound history, grouped manifests, prompts, request bodies and ids are byte-identical.

## Open decisions

- Whether the tool downsamples large sheets (UNVERIFIED); native pixels are guaranteed in the file sent, not inside the model.
- Refusal policy for EXIF orientation and CMYK originals (ICC is handled by run-aligned sheets above).
