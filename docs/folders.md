## Facebook Posts and year-first months — latest 29 September 2026

The former `2026` folder is now the shared `Facebook Posts` folder (same Drive ID). All years coexist underneath it. Use `Graphic Designs / Facebook Posts / YYYY-MM - Month YYYY / DD-MM-YYYY to DD-MM-YYYY / NN - Weekday DD-MM-YYYY / NN - Slot - Resolved perfume - DD-MM-YYYY`. For example `2026-09 - September 2026`, `2026-12 - December 2026`, `2027-01 - January 2027` sort chronologically. No extra year folder. Weeks still belong to the month/year of their Monday, including crossing weeks. Flat reusable libraries remain siblings of Facebook Posts. This supersedes all historical year-folder and MM-only month rules below.

Use `scripts/folder_names.py` for future routing. Existing month folders are renamed in place by `scripts/migrate_facebook_months.py` under the desktop delivery lock, preserving IDs/inodes with collision checks, backups, a durable journal and updated transfer paths. An incomplete migration holds delivery. Do not copy folders or bypass current file/parent/QA/timing checks. The former temporary year alias is removed now that Facebook Posts is the canonical hierarchy.

## Chronological folder names — latest 28 September 2026

Sort managed schedule folders by name using fixed numeric order: `01 - Monday DD-MM-YYYY` through `07 - Sunday DD-MM-YYYY`; inside a day, `01 - Morning - Brand Perfume - DD-MM-YYYY`, `02 - Midday - ...`, `03 - Evening - ...`. Year (`2026`), padded month (`09 - September 2026`) and week (`28-09-2026 to 04-10-2026`) names already sort correctly within their parents and stay unchanged. Crossing weeks still belong to Monday's month/year. This supersedes unprefixed day/slot names. Flat reusable libraries keep their existing names.

Use `scripts/folder_names.py` for every new route. Existing managed folders are renamed in place under the desktop worker lock, with verified Drive IDs, collision checks, backups and a durable migration journal; reconcile saved routes, verified chains and receipt paths together. Never create replacement folders or copy deliverables to implement a rename. An incomplete migration holds delivery for reconciliation. Preserve historical source/media QA and user decisions; automatic acceptance may re-evaluate the same media against the renamed, same-ID destination. The team's unrelated legacy week stays untouched.

## Reusable flat perfume-bottle library — latest 28 September 2026

Every exact perfume presentation for which we produce visuals must have one reusable, inspected transparent PNG in `Graphic Designs / Perfume Bottles`, beside `2026`, `Celebrities` and `Theme Collections`. The folder is flat. Use `Brand - Name - Subtitle - Size.png`; omit absent fields. Reuse the existing stable presentation ID across posting jobs, never duplicate a bottle because it belongs to several categories or appears on another date. This supersedes `Scent Categories / <Category>` copies. Category membership remains source-backed catalog metadata.

At intake and before weekly theme selection run `scripts/bottle_library.py inventory`. It inventories actual files/Drive IDs/hashes through the personal Drive desktop mount, compares saved receipt identities, and reports produced jobs not yet linked to the catalog. Match existing exact brand/variant/concentration/size before preparing a missing cutout. Unknown incoming files are candidates pending source/material/label/edge QA, not trusted matches based on names. Read errors preserve the last successful inventory. `scent_categories.py plan` performs a fresh library check and uses only reconciled available cutouts. No eight-perfume production post until eight distinct suitable perfumes share a supported category; keep one persisted plan per week, least-used-first with saved random ties, and avoid repeated sets when alternatives exist. Theme collections remain square only.

Prefer suitable original transparent photographs, otherwise use inspected authentic references to prepare a transparent derivative. Preserve original shape/lettering and opaque surfaces; inspect glass on light, dark and coloured backgrounds. Alpha compositing approximates transmission and cannot recreate physical refraction of arbitrary scenery. Store source hashes, prompt, material observations and exact cutout QA locally. Do not use derived bottles as product truth. New/changed cutouts must pass QA before the existing desktop worker releases them; reusable asset-library delivery is independent of posting dates. The worker updates the same file ID for changed bytes and emits its normal Mac upload notification. No connector writes, extra scheduler, automatic paid retries or unattended model generation. Original evidence, rejected cutouts and QA previews stay local.

## Square-only theme collections, aligned bottle scale — latest 28 September 2026

The eight-perfume theme collection is square only (1440×1440). Do not generate, reflow, queue or deliver its feed/story/landscape variants. This exception applies to theme collections and their examples; ordinary perfume image sets keep their existing format families. Regenerate all 70 local layout tests as squares and expose only square in the category lab. Current shared examples are three squares, not 18 files.

Use fixed outer/middle column axes at 14.5%, 50%, 85.5% of canvas width in every row, independent of label length, source crop or row. Give every bottle the same target height (18% of square height), with one shared maximum width (20.5% of canvas width) for naturally wide shapes; preserve proportions, never stretch or use different middle-row limits. Align bottoms per row, centre alpha-trimmed visible bottle bounds on the column axis, and retain shared name/brand baselines. Source cutouts must be tightly bounded; demo source crops remain visibly marked layout tests. Validate measured centres, shared size rule and baselines in every output, then inspect actual bottle silhouettes. The centre mood collage does not pull side columns inward. Cache previews by file hash so an updated layout replaces the previous image in the browser.

## Theme collection delivery folders — 28 September 2026

Eight-perfume theme posts go in `Graphic Designs / Theme Collections`, a sibling of `2026` and `Celebrities`. Real finished posts are flat in this base folder, named with date, theme, plan ID and format; do not create per-theme or per-week subfolders. Reusable transparent bottle cutouts use the flat `Perfume Bottles` library.

Quentin explicitly authorizes sharing layout-test examples in the one subfolder `Theme Collections / examples`. The existing desktop worker handles a separate exact-hash nomination manifest (`data/state/category-examples.json`), never the production roundup ledger. Keep visible test banners and EXAMPLE filenames: random demo bottles are not scent recommendations. Examples do not receive production acceptance, bypass real-post QA, satisfy stock/category eligibility or change appearance counts. Unnominated tests, sources and internal reports remain local. This narrowly supersedes the earlier absolute prohibition on delivering category tests; real posts still reject all demo assets. Future examples need deliberate nomination, not automatic upload of the entire test directory. The current shared sample is Fire Angel, Storm Angel and Mist Angel in square only. No new scheduler, model call or connector upload. Reserve folders and bind Drive IDs; preserve file identity on revisions and distinguish desktop handoff from verified cloud delivery.

## Separate celebrity library — 28 September 2026

Quentin requests an additional reusable celebrity library outside the yearly schedule folders. Keep the scheduled originals and mirror all current celebrity-card formats to `Graphic Designs / Celebrities`, with no subfolders. Use `Person - Perfume - YYYY-MM-DD - Slot - Format.png` filenames so every celebrity image is visible together and separate campaigns remain identifiable; source portraits, old attempts and internal evidence are excluded. This does not change celebrity research, quality checks, source claims or permissions.

The existing desktop worker calls `scripts/celebrity_library.py` after normal release. It only mirrors current accepted, QA-passed celebrity files whose exact bytes have already been released through the verified scheduled destination. This prevents the library from bypassing delivery timing. Folder creation is reserved locally, then bound to Drive IDs; unknown collisions, moved/replaced folders or uncertain writes hold for reconciliation. Library copies have independent `library:celebrity:<format>` receipt slots; revisions replace both copies in place without changing their respective IDs. No model calls, manual connector uploads or additional scheduler. Mac notifications identify real library batches; handoff and cloud readback remain separate. The temporary supervised-production hold leaves this uploader active.

# Approved delivery folders

The team’s historical week remains untouched. Our prepared weeks now use padded full-year dates plus day/slot ordering prefixes; no slash-name aliases.

```text
Facebook Posts/
  2026-09 - September 2026/
    28-09-2026 to 04-10-2026/
      01 - Monday 28-09-2026/
        01 - Morning - Dior Bois d’Argent - 28-09-2026/
        02 - Midday - Givenchy Gentleman Eau de Parfum - 28-09-2026/
        03 - Evening - Dior Sauvage Eau Forte - 28-09-2026/
      02 - Tuesday 29-09-2026/
      07 - Sunday 04-10-2026/
  2026-12 - December 2026/
    28-12-2026 to 03-01-2027/
      05 - Friday 01-01-2027/
```

Whole Monday–Sunday weeks belong to Monday’s year/month. The full ISO posting date remains the day ancestry key; each posting job ID resolves its own perfume destination. Match exact names within verified parent IDs. `match_day_folder` rejects ambiguous, moved, or unexpectedly renamed folders; never duplicate a saved folder because its name differs. Reverify the perfume → day → week → year-month → Facebook Posts → delivery-root chain before upload. Legacy folders are untouched.

Keep approved deliverables inside the slot/perfume folder, with explicit slot/product/role/format and content-version filenames. Sources and drafts remain local. See docs/drive-delivery.md for the upload queue and receipts.

Added by Quentin on 28 September: `NN - Slot - Resolved perfume name - DD-MM-YYYY`, with Morning, Midday or Evening. Include the brand and exact researched variant. No date-only destination fallback when `folder_policy.per_perfume` is enabled. Missing, renamed or ambiguous perfume folders must be reconciled before delivery; never create duplicates by guessing.
