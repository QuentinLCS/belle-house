# Theme layouts and the Theme Collections library (theme-library-r1)

## Layouts and subjects

`config/theme-layouts.json` (`scripts/theme_layouts.py`) catalogues layout families. A **layout** is the visual family; the **subject** (scent category, persona, season, element, zodiac…) is declared separately by each series. The catalogue renders, generates and delivers nothing; renderers keep reading their own settings, and `check_against_runtime()` checks the two agree.

| Layout | Status | Format | Notes |
|---|---|---|---|
| `split-artwork-list-r1` | default for real square collections | 1440 square, 6 items | `category_roundups.default_layout: split_list` |
| `ring-eight-r1` | retained | 1440 square, 8 items | explicit `layout: ring` only |
| `atmospheric-scene-carousel-r1` | available, not a default | native 1080×1350, 2–10 members | registered from the 26 Oct scent-guided and 27 Oct Halloween personality carousels; scripted text overlays, no readability or QA pass claimed |
| `atmospheric-scene-scooped-frame-adaptive-r1` | available, not a default | native 1080×1350, 2–10 members | Quentin's option B, approved 19 Oct 2026: scooped text frame, adaptive palette (light cards on light scenes, dark on dark, hues from the scene), Belle House logo unframed on the photo; re-displays existing masters through the pinned panel theme `source-carousel-panel-theme-b-r1` (display `source-carousel-display-r3-adaptive-b`); scripted text, no QA pass claimed |
| `atmospheric-scene-framed-text-r1` | pending, kept for history | native 1080×1350 | earlier framed-panel candidate; never usable |

Only `default`, `retained` and `available` layouts are usable. A default changes only by an explicit edit of the catalogue; validation refuses a second `default` without an explicit `defaults` entry. Nothing is re-rendered when a direction is selected.

## Library copies of delivered thematic carousels

Opt-in: `category_roundups.theme_library {enabled, revision: theme-library-r1, manifest, authorization_basis}` plus the root-adopted manifest `data/state/theme-library.json` (`theme-library-manifest-r1`, a `state_patch.py` orchestrator target). Each series pins its job, carousel slug and binding (hash and digest), layout, edition token, subject and Theme Collections folder, and every member's current original receipt: transfer, bytes, Drive file and parent, destination name, provenance digest, known-defects digest and master hash.

- **Source.** The dated original's exact bytes, read from the Drive mount. Local output cleanup cannot change them.
- **Authority, at plan time and before every write.** The live carousel row and binding are unchanged and are never an exact-view (`view_profile`) carousel. The manifest covers the complete family in binding order. The current slot still points at the pinned transfer, which is `cloud_verified`, with no uncertain transfer on the original job. The rename-aware receipt matches. The receipt's own pins are replayed by hash before parsing: first-try manifest and authorization, carousel chain (its master must equal the pinned master) and render receipt (its output must equal these bytes). The original is not print-marked or under a byte hold, its week is not retired, it sits in its job's current verified five-level route with the same Drive IDs and bytes, and it is a native 1080×1350 PNG.
- **Complete family.** A series creates no folder and writes no file unless every outstanding member passes. Sequential writes stop at the first failure; anything uncertain holds the series for reconciliation and is never retried.
- **Destination.** `Theme Collections / <series folder>`, re-derived from config and bound folder reservations, never from the submitted body. Several series and layout editions may share a subject or question folder, including an existing bound roundup question folder; only `examples` is reserved. Filenames carry `<date> - <slug> - <layout> <edition> - NN of TT - <member> - Portrait 4x5.png`; manifest validation refuses two members with one filename, and an unrecorded file or folder at the target holds.
- **Writes.** `desktop_delivery.write_file` re-derives the whole authority before reservation and again before opening, then checks the newly created empty file against the canonical path and authority once more before copying. Bodies carry the `theme_library` marker (pinning folder IDs and path), the original's `known_defects` verbatim and `quality_pass_claimed: false`. Recovery checks the journal read-only and restores nothing.
- **Never.** No generation, re-render, replacement, rename or deletion of a copy; no roundup ledger, appearance or quota change. A recorded copy that goes missing or changes holds and is never re-sent. Copies stay after their originals age out, and checking them never downloads an online-only file.

Runs: `desktop_delivery.py theme-library [--dry-run]` under the desktop lock (no `Store.state()` or QA replay). Isolated hooks also run after `workflow-finished` publishing (skipped after a blocked publish), in held event-mode ticks, before final-only local cleanup and in normal maintenance. A hold here never changes another result. Handoff is local; cloud readback is separate.

## Editions and replaced originals

A new layout version of an enrolled carousel is a new **edition**: a new series id with its own `edition` token and layout. Its copies sit beside the earlier edition's in the same folder, under distinct filenames. Earlier editions stay in the manifest unchanged. A fully mirrored series never re-checks its originals, so replacing the scheduled slots in place (for example with the adaptive B display) leaves its copies as they are. Build the next manifest with `theme_library.py propose --spec <new editions> --keep data/state/theme-library.json`, which carries every adopted series over verbatim and refuses a reused series id. Re-pinning an adopted series to new bytes is refused at sync, because a copy is never replaced. A layout used by an enrolled series must stay usable.
