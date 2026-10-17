# normalized-input-copies-r1 (scoped proposal)

**Why.** A grouped bag/jewellery role whose authentic originals carry more than three ICC profiles cannot use `authentic-input-sheets-r1` or `smaller-input-copies-r1`. Both keep each profile, and sheets never mix profiles. The 2026-10-28-midday Bambino `studio_fifth` group (26 variants, 109 originals, five profile cohorts) is the first case. Quentin authorized it: "Use these input copies; preserve originals".

**What.** Run explicitly per contract:

`scripts/input_sheets.py stage-normalized <contract> --authorization <receipt> --max-edge N`

This writes model-input-only copies into a new immutable folder. For each original, in group order:
- **Colour:** the embedded ICC profile is converted to one pinned sRGB target (LittleCMS, relative colorimetric). A profileless RGB original is recorded as assumed sRGB and left untransformed.
- **Alpha:** never colour-transformed.
- **Size:** LANCZOS at native aspect, long edge ≤ N, never upscaled, cropped or padded.

Every copy shares the target profile, so the existing packer gives at most three lossless sheets, each capped at 40 MP and never shrunk further. The contract marker is:

`{revision: normalized-input-copies-r1, copies: {max_edge, colour: sRGB}, authorization, manifest}`

Request replay is read-only. It re-derives every copy, sheet and the manifest from the native originals, including the target-profile bytes and the Pillow/LittleCMS versions, and rejects any difference.

**Authorization.** A `scoped-user-instruction-receipt-r1` whose scope matches exactly:
- `job`
- `roles` containing the role
- `variants` and `authentic_originals` equal to the actual counts
- `max_edge`
- `colour_normalization: sRGB`
- `model_input_only: true`
- `native_originals_preserved: true`

Grouped roles only.

**Refusals.** Non-RGB/RGBA modes, multi-frame files, EXIF rotation, and unreadable or non-RGB ICC profiles fail preparation. Profiles are never stripped and originals never dropped.

**Unchanged.** Native sheets, smaller-input-copies-r1, focus roles, prompts and the compiler. The prompt maps tiles by original sha256 exactly as before.

**Not claimed.** Colour fidelity of the copies, image quality, or provider handling of sheet dimensions. No generation, retry or upload is authorized.

## Root adoption and reviewed clarifications — 14 October 2026

The scoped runtime is installed after independent code review and 45 passing installed tests. This documentation does not grant general conversion authority. The initial authorized Bambino `studio_fifth` uses a maximum edge of **1,024 pixels**, all 109 originals and all 26 variants. Other uses require their own matching explicit receipt.

Alpha is not colour-transformed; it is resampled with the image when resizing. The LittleCMS sRGB target has its creation date and profile ID zeroed, with target hash and Pillow/LittleCMS versions pinned. Historical and unmarked requests retain their bytes; the new marked request uses the existing tile-mapping mechanism, without claiming its full prompt equals the unmarked base.

The actual five-input Bambino request returned an image. This confirms acceptance of those exact sheets for that request only; it does not establish general provider limits or visual fidelity. Independent QA recorded 30 depicted bags against 26 requested variants, with the defect preserved and no automatic retry.
