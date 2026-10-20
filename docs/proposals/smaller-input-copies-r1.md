# Smaller AI-input copies (`smaller-input-copies-r1`)

Status: proposal authored by Claude Opus (historical authorship). It needs review under the organization workflow and root adoption.
It does not change r120 `authentic-input-sheets-r1` or `authentic-input-sheets-identity-r1`.

## Why

Quentin, for 2026-10-22 midday Givenchy Antigona Wallet on Chain (Mini): "Use smaller input copies;
preserve all originals". The grouped `studio` and `studio_fifth` roles must show all seven verified
variants (35 authentic originals). Their two ICC cohorts are 179.4 and 232.2 million native pixels. Each
cohort is larger than Pillow's decompression error limit, so lossless native sheets need four or more
sheets, which exceeds the five-input image tool limit. The authorization covers that job and those two
roles only. It does not cover other products, including Pinch.

## What it does

`scripts/input_sheets.py stage-copies <contract> --authorization <receipt> --max-edge N [--out DIR]` is
explicit and never automatic. It is the only writer:

- It re-authenticates every variant identity, the availability pins and the exact ordered `product_inputs`
  (`variant_group.check_sources`).
- Each original's bytes are re-hashed and decoded read-only. Only single-frame L/LA/RGB/RGBA without EXIF
  rotation is accepted; anything else is refused, never converted.
- Each original gets a **smaller AI-input copy**: LANCZOS in its own mode, long edge `max_edge`
  (256..2048), short edge at the rounded native ratio. Originals already within `max_edge` are copied
  unresampled, so nothing is upscaled. The ICC bytes are copied unchanged, with no profile conversion and
  no crop, rotation, mask, recolour or synthesis.
- The copies are packed losslessly onto at most three neutral sheets that never mix ICC profiles (the same
  `_partition`/`_grid` as r1). A sheet above 40 MP is refused; nothing is shrunk automatically.
- The manifest (`smaller-input-copies-manifest-r1`) records the honest description, the copy policy, the
  authorization pin and `variant_group_sha256`. It also records each variant's id, canonical identity hash
  and original indices; each original's path, sha256, native size, mode, ICC hash, variant and ref id; each
  copy's path, sha256, size, mode, ICC hash and whether it was resampled; and each sheet's tiles (logical
  original, original sha256, copy sha256, box).

The contract marker is:

```json
"input_sheets": {"revision": "smaller-input-copies-r1", "copies": {"max_edge": 1024},
                 "authorization": {"path": "…", "sha256": "…"}, "manifest": {"path": "…", "sha256": "…"}}
```

The authorization receipt (`scoped-user-instruction-receipt-r1`) must name the exact job and role, the
variant count and the original count.

## Replay

`model_inputs` is read-only. It re-derives every copy and sheet from the native originals and compares the
decoded pixels, mode, size and ICC. It then requires the manifest to equal the deterministic manifest,
with file hashes read from disk. Requests send three sheets, then the creative original, then the guide
(five inputs). Each sheet input carries `input_copies: smaller-input-copies-r1`. The prompt's
`image.tile` line is unchanged and maps each tile to its original.

## Limits

- The copies are not lossless original pixels. The native originals stay unchanged and remain the identity
  authority.
- Provider handling of these sheet dimensions is untested. A rejected or uncertain call is reconciled and
  never retried automatically.
- A Pillow or libjpeg change that alters decoding or LANCZOS output makes replay fail closed.
- r1 and identity-r1 never fall back to copies. A copy manifest cannot pass as r1, because r1 re-renders
  native pixels.
