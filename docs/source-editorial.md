# Source-bound editorial graphic (AGENTS r126)

One narrow route for a root-bound source row whose brief asks for a symbolic graphic rather than an authentic product set. It served exactly the Bvlgari buying guide `2026-10-21-midday` (row 104, now 105). Plans and reviews: `outputs/rolling-20261013/editorial-route-plan-r4-opus.md` (delta on r3/r2) and `editorial-route-plan-r4-medium-review.json`.

**Retired for that job (AGENTS r134; future multi-item grouping follows r135).** Buying guides follow the normal product workflow; a content type never selects this route. Once root removes the binding, the delivered editorial and its chain stay as history and no longer pass the live gates below, so the enrolled manifest must drop the member before the binding goes.

## Deliverable

- One square 1440×1440 graphic (root editorial choice, not recovered carousel history).
- One symbolic generic key scene; no jewellery, Bvlgari item, SKU, metal or stone claim.
- Collection names quoted exactly from the sheet; optional styling lines (at most two) only from a pinned official excerpt.
- The authentic BVLGARI logo through `brand_logos` (render fails until intake passes) and the Belle House logo in the best fixed slot.
- The Messenger CTA, styling explanation and product-question invitation stay in the caption. `cta` is not a line role.

## Scope (`production_scope`)

- `editorials.<job>`: the exact binding (`templates/source-editorial-binding.json`). A valid binding moves the job to `editorial_drafts`, never `ordinary`. A stale or invalid binding is held as `editorial_binding_mismatch`.
- `source_holds.<job>`: `{source_row, brief_revision, source_sha256, reason}`. An exact match is held as `source_bound_editorial_pending`. A changed row is held as `source_hold_stale`. Rows 121 and 127 use this (current config pins; the r126 text first said 120/126); it is preparation only. Their successor route is the separate [source carousel](source-carousel.md), which root binds by replacing the hold in one patch.
- A job named in more than one binding is held as `scope_binding_conflict`. An editorial sharing its `(date, slot)` holds every record there.
- With neither key present, the projection is byte-identical to before.
- `require_editorial(root, job, purpose=…)` re-reads the live row, assignment, receipt and pinned facts every time. Every editorial gate goes through it.

## Route

`scripts/source_editorial.py`:

1. `prepare` is idempotent. It writes only the request file: creative original first, deterministic guide last.
2. Root registers one `authorized` attempt row.
3. `preflight_dispatch` re-checks the live binding and every input hash before `first_try_generation.require_new`, and writes nothing.
   `prepare` and `preflight_dispatch` also run the full r83 inventory check against the active workflow run (`drive_reference_review.validate_active_run_inventory`), as the source carousel does; chain verification does not. A request from an earlier run is prepared again from the new run's inventory into a new `out_dir` (the old member folder refuses changed inputs); root then registers the attempt for the new request ID, since an `authorized` attempt names the old one.
4. One first-try call. Errors are reconciled; nothing is retried.
5. `bind`, then `render` to a fresh path, then `member_record` for root enrollment. `verify_chain` re-derives the whole request body from the live binding and re-pins the creative original, guide, selection manifest and inventory against their current bytes. The render receipt keeps the exact request and input pins, and `verify_member` requires them to equal the re-verified chain.

The leaf folder is `desktop_folder_provision` revision `desktop-source-editorial-folder-provision-r1`. Its route is `{level: source_editorial, job, binding_sha256, folder_name}` and is returned only through `resolve_route(..., editorial=…)` after `require_editorial`. Ordinary callers, including the date fallback, never receive it. The obsolete-schedule archive keeps the leaf current.

## Delivery and recovery

These paths re-verify the exact member (receipt, chain, request inputs, master, logos, fonts and live binding) through `source_editorial.verify_member`:

- the manifest `asset`;
- `authorize_plan`;
- `recheck_before_write`;
- `check_authority` (reserved and handed);
- interrupted-transfer recovery (`recover_editorial_check`).

Editorial members and bodies never carry `generation_binding`, `cloud_derived_half_card` or `cloud_derived_ordinary`. The trigger is the provenance key or the `editorial:square` slot, so a stripped marker is still checked.

Recovery never publishes. If an editorial check fails, recovery records `editorial_provenance_failed_left_for_review`, restores nothing and leaves the transfer `needs_attention`. Recovery does not re-resolve `folder-routes.json`: restoration keeps the existing inode, Drive-ID and backup checks, while forward delivery re-validates the route through `current_job` and `destination`.

The filename is `01-buying-guide-key - Square - 1x1.png`. Release follows r125 (posting date −7). Root enrolls and the desktop worker is the sole publisher.
