# Production scope (AGENTS r110)

One perfume per morning, midday and evening slot for new production. `scripts/production_scope.py` projects the expanded queue (the same expansion `Store.inputs` uses) into:

- `ordinary`: unchanged job records that may receive their usual new work;
- `exception_drafts`: one master draft per bound exception slot (`kind: single_master_draft`, `scope.masters: 1`, `derivatives: format_exports_only`; no five-photo family, scent cards, celebrity, video or story). The master may be one directly generated cohesive photograph; assembling a composite or collage is never required;
- `held`: excess, ambiguous, exception-member and unresolved jobs (grouped or standalone), jobs under a stale binding, and every perfume, draft or unresolved row whose actual `(date, slot)` is shared with another source record;
- `excluded`: Simon and real/original-footage rows, removed before counting;
- `notices`: `channel: root_report` entries, written by `read_schedule.py` into the review report (dated notices in their planning-week section, undated ones once; AGENTS r123). No external messaging.

## One perfume per actual slot

The cap holds across every supplied record, not only inside one group. When two source records (direct duplicate records or different groups) share an actual `(date, slot)`, their perfume jobs and drafts are all held with a `duplicate_perfume_in_slot` notice; none becomes a primary or an editorial. Bags and jewellery stay ordinary unless they share a slot with an exception draft (`same_slot_ambiguous_with_exception`). `read_schedule.py` still rejects raw duplicate slots.

## Consumers

- `planning.build_new_day_plan(..., scope=...)` requires the projection for every new plan. Only ordinary jobs become new entries or the video job; others appear under `production_scope.held_jobs`. Saved entries in `existing_job_ids` stay byte-identical and are listed as `history_only` when no longer ordinary.
- `image_request._prepare`, `image_request.preflight` and `seedance.submit` call `production_scope.require_new_production` before any request, usage, guide, budget or POST write. Preflight applies it to every role and category before other readiness checks; only a binding whose `verify_chain` passes for that exact request is bound history and skips it. A binding file alone proves no prior execution (r109 still rejects an invalid binding on a perfume studio request).
- Not gated: `verify_request`, `verify_chain`, verified bound replays, delivery, `desktop_seasonal_graphic` and the stored queue.

Without a readable `data/queue.json` holding a `jobs` list, the gate refuses every new preparation, unbound preflight and submission: nothing can be proven ordinary or within the cap. Tests that isolate later stages name their rows through `tests/scope_evidence.py`.

## Bindings (root applies through `scripts/state_patch.py`)

```json
{"production_scope": {"revision": "one-perfume-per-slot-r1",
  "primaries": {"<slot>": {"status": "approved", "authorization": "<user words>", "source_row": 0,
    "brief_revision": "<sha256>", "job": "<slot>--<slug>"}},
  "exceptions": {"<slot>": {"kind": "one_cohesive_master", "status": "approved", "authorization": "<user words>",
    "source_row": 0, "brief_revision": "<sha256>", "depicted_job_ids": ["<slot>--<slug>", "..."],
    "draft_job": "<slot>##<slug>", "route": "<root-managed route>", "existing_master": {"path": "...", "sha256": "..."}}}}}
```

`source_row` and `brief_revision` must equal the queue group's `source_job`, and `depicted_job_ids` must equal the group's perfume children exactly. A slot never has both. A binding on a single-product row or a missing row creates nothing and is reported. Exception drafts never use ordinary image roles or five-photo contracts.

## October 16 evening (row 86)

Quentin's latest instruction rejects the old four-photo collage as the exception draft. That collage (`2026-10-16-evening##seasonal-graphic`, `outputs/next-week-20261009/seasonal-combined-r1`, `desktop_seasonal_graphic`) stays cloud-verified history with its recipe unchanged. The bound draft is `2026-10-16-evening##seasonal-generated-draft-r2`: one directly generated cohesive photograph of all four perfumes, made with the actual online creative image as its direct scene reference, pinned at `outputs/next-week-20261009/seasonal-generated-draft-r2/master.png` (sha256 `2185278375e537404b7b3a97ab61a654ef78a30ec26e6ed1a351c8d94c5ff70b`). Export only that master's formats, with no other family. It has no approved QA or cloud delivery until separately evidenced.
