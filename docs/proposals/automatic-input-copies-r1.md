# Automatic input copies (`automatic-input-copies-r1`)

Status: proposal authored by Claude Opus (`claude-opus-5-5`, historical authorship). It needs review under the organization workflow and root
adoption. It changes no existing revision, receipt, manifest, request or prompt.

## Why

Quentin, 14 October 2026: "when copies are too big, fix it automatically rather than asking everytime, same method
here, use opus for code changes and review with gpt". Until now each oversized grouped role needed its own scoped
receipt (`smaller-input-copies-r1` for Antigona, `normalized-input-copies-r1` for Bambino). Chiquito
(`2026-10-24-midday`, 19 variants, 90 originals, 3 ICC profiles) is the next case: its native first sheet is
578 MP, above Pillow's decode limit.

## What it does

Ordinary `image_request.py prepare` (below) and the standalone `scripts/input_sheets.py stage-auto <contract> [--out DIR]`. One standing receipt at the fixed path
`data/state/authorizations/automatic-input-copies-r1.json` authorizes it. Root adopts that receipt once; it carries
no per-product job, role or count.

1. **Scope.** Refuses with a clear reason:
   - focus roles
   - single identities (no `variant_group`)
   - a contract that already carries any `input_sheets` marker

   It then re-authenticates every identity and the exact ordered `product_inputs` (`variant_group.check_sources`).
2. **Budget.** The sheet budget is `min(3, 5 − non-product inputs)`. Non-product inputs are counted conservatively:
   every `selected_file_ids` creative, the guide, and the edit source when present. A budget below 1 is refused.
   The manifest records the budget and its breakdown.
3. **Direct.** If the originals plus non-product inputs total 5 or fewer, `stage-auto` writes nothing and returns
   no marker.
4. **Probe.** Each original is probed one at a time, by header only: it is re-hashed, then single frame, mode, EXIF
   orientation, ICC bytes and native size are read. Every embedded profile, whatever the strategy, must parse
   (LittleCMS) and describe the original's own colour space (GRAY for 1/L/LA, RGB for P/RGB/RGBA). It is only read,
   never converted, rewritten or stripped. The decision step allocates no canvas (tested).
5. **Decide** (`_decide`). The decision is arithmetic only; the strategies are tried in order:
   - **Native** lossless sheets, chosen when distinct profiles ≤ budget and every sheet is ≤ 40,000,000 px (the
     cap now applies to native sheets too). The layout equals r1's (tested pixel-for-pixel).
   - **Copies**, used when distinct profiles ≤ budget: ICC-preserving `smaller-input-copies-r1` copies at the
     largest integer `max_edge` in 1024…256 whose every sheet fits. Accepted modes are L/LA/RGB/RGBA.
   - **Normalized**, used only when distinct profiles exceed the budget: `normalized-input-copies-r1` sRGB copies
     with the same search. Accepted modes are RGB/RGBA.

   Copies are never normalized just to rebalance sheets.
6. **Stage.** The chosen strategy is streamed one sheet at a time and one original at a time: decode one original,
   copy it, write the copy, paste it, release it. Each original is decoded once; only one canvas is live, within the
   cap. The output is written to a temporary sibling folder under an exclusive `.staging-lock`. It is then published
   with an exclusive no-replace rename, because ordinary POSIX `rename` silently replaces an empty destination
   directory. Any failure removes that operation's temporary folder and publishes nothing.

   - **Primitives:** macOS uses `renamex_np(RENAME_EXCL)`. Linux uses `renameat2(RENAME_NOREPLACE)`, verified in a
     `python:3.13-slim` container.
   - **Fail-closed cases:** other platforms, a missing libc symbol, or a filesystem that rejects the flag
     (`EINVAL`/`ENOSYS`/`ENOTSUP`) all refuse, and nothing is published.
   - **Existing destination:** a destination that appears during staging, including an empty directory, is left
     untouched with its inode and contents. Its owner reconciles it, and a later preparation then publishes
     normally (tested).

Only `Infeasible`, a capacity arithmetic result, moves to the next strategy or edge. These failures are all
terminal and never fall back:

- hash mismatch, missing file or truncated payload
- decompression bomb (Pillow defaults unchanged)
- EXIF rotation
- unsupported mode for the required strategy (refused, never converted)
- an unreadable embedded ICC profile, or one whose colour space does not match the mode, on any strategy
  (refused, never stripped or converted)
- policy, identity or scope failure
- no edge in 256…1024 fitting

The marker is:

```json
"input_sheets": {"revision": "automatic-input-copies-r1",
                 "policy": {"path": "data/state/authorizations/automatic-input-copies-r1.json", "sha256": "…"},
                 "choice": {"strategy": "copies", "max_edge": 730},
                 "manifest": {"path": "…", "sha256": "…"}}
```

The manifest (`automatic-input-copies-manifest-r1`) records:

- the policy pin, `decision` (budget, distinct profiles, native sheet pixels, chosen strategy and edge, chosen sheet
  pixels, and the edge+1 sheet pixels that prove the edge is the largest), copy policy, Pillow/LittleCMS runtime and
  layout
- each variant's id, identity hash and original indices
- each original's path, sha256, size, mode, ICC hash, variant and ref id (plus `source_profile` when normalized)
- each copy's path, sha256, size, mode, ICC hash and `resampled` (plus `colour_transformed`)
- each sheet's tiles (original index, original sha256, copy sha256, box), and `packing` when profiles regroup

## Automatic in ordinary preparation

`image_request._prepare` calls `input_sheets.auto_contract` after the existing source gates and before
`build_request`. The source gates are first-try, production scope, run, direct profile, source brief, studio set and
`validate_framing(require=True)`. When everything below holds, the call stages and derives once; otherwise it
returns the source path with nothing written.

- **Conditions:**
  - the adopted receipt exists at its fixed path
  - the contract is an unmarked grouped role
  - no immutable request or durable usage receipt pins the source contract path (`inspiration_selection._usage_records`)
  - direct inputs exceed five
- **Derived contract:** `<stem>.automatic-input-copies-r1-<source sha12>.json`, in the **same directory**. It is the
  source document plus `input_sheets` only, so every contract-relative path keeps its meaning. It is published
  no-clobber with `os.link`. The source bytes are never written.
- **Staged folder:** `input-auto/<stem>-<source sha12>/`, published atomically. It holds the sheets, the copies, the
  manifest and `derivation.json`. That receipt pins source {path, sha256}, derived {path, sha256}, the policy pin and
  the marker; it sits inside the folder, so sibling scans see no extra JSON.
- **Reuse and hold:** an existing bundle is reused only if it is complete and exact:
  - the receipt pins match
  - the derived bytes equal source plus marker
  - a read-only replay of every copy and sheet passes

  A missing receipt, edited or forged derived contract, or leftover staging claim holds with "root reconciles";
  nothing is overwritten or removed.
- **Failure and rollback:** any failure after derivation and before the request folder is created rolls back exactly
  what this call created (identity-checked, newest first). After publication, they are immutable active inputs of
  the request.
- **Request:** `build_request`, the count gate, `check_siblings`, first-try with the exact request id, drive review
  and the closed-box review all run on the derived contract. The request pins the derived contract.
  `build_request`, `verify_request` and `preflight` stay read-only and never stage.
- **Additional-generation contracts:** these are held with a clear error. Their authority names a request id that the
  derived path would change.
- **Without the adopted receipt:** behaviour is byte-identical and the five-input limit fails honestly.

## Replay

`model_inputs` routes the new revision explicitly. Replay is read-only (tested, including mtimes):

- It re-validates the policy at its fixed path and re-decides from header probes.
- It rejects a marker whose policy pin or `choice` differs from the deterministic choice, including a smaller edge or
  an unnecessary normalization.
- It re-derives every copy and sheet one at a time and compares decoded pixels, mode, size and ICC.
- It rejects linked or out-of-project files, then requires the whole manifest to be equal.

Sheet inputs carry `input_copies: automatic-input-copies-r1` and `input_strategy`. The `image.tile` clause maps tiles
by original sha256, unchanged.

## Real-header arithmetic (probed read-only, 14 October 2026)

| Group | Budget | Choice | Sheets | Largest sheet |
|---|---|---|---|---|
| Chiquito 90 / 3 ICC | 3 | copies, edge 730 (ICC kept) | 68 / 10 / 12 | 39,991,328 px (731 → 40,086,488) |
| Chiquito | 2 | normalized, edge 866 | 45 / 45 | 39,917,124 px |
| Bambino 109 / 5 profile keys | 3 | normalized, edge 1024 | 37 / 36 / 36 | 34,298,880 px |

Chiquito's native sheets are 578,440,750 / 17,413,704 / 31,588,480 px, which matches the blocker evidence. The
former 1024/768/512/256 ladder would have chosen 512.

## Authoring rule (mandatory, adopted with the code)

- **Unmarked contracts.** New ordinary grouped bag/jewellery contracts start unmarked. Nobody adds `input_sheets` by
  hand or runs a manual `stage*` command; `image_request.py prepare` is the only route.
- **Returned pin.** Downstream preflight, bind, exports and delivery use the returned request record and its exact
  derived contract pin.
- **request-id.** `request-id` stays read-only. For a source that prepare would derive (or has derived), it refuses
  and names the derived contract (`input_sheets.auto_preview`, sharing prepare's eligibility code). It never prints a
  source-only id.
- **Template.** `templates/input-sheets.json` carries this recipe as its default, and the r120 marker example is
  labelled historical/scoped only.
- **AGENTS.** The mandatory r130 entry is in `AGENTS-and-template.PROPOSAL.md`.
- **Unchanged.** Historical and scoped markers (including the current Chiquito 720 smaller-input-copies contracts and
  requests), focus roles, single identities and additional-generation contracts are unchanged.

## Cleanup protection and retirement

- **Discovery scope.** `reusable_inputs.discover` and `refresh` find every `input-auto/<stem>-<sha12>/` bundle in
  `assets`, `data/plans`, `outputs`, `data/references` and registered roots. `data/references` is scanned for bundles
  only; it gets no new notes-spec scanning, and registered roots keep theirs.
- **What a verified receipt protects.** Each bundle's verified `derivation.json` declares, with exact pins:
  - the receipt itself
  - the source and derived contracts
  - the policy
  - the manifest
  - every original, copy and sheet

  Two fields separate them. The authentic native originals (from the verified manifest), the source draft and the
  standing policy are declared under `automatic-input-retained.*`, which no retirement releases. The receipt, derived
  contract, manifest, copies and sheets are disposable members declared under `automatic-input-copies.*`. These
  protections hold through every existing cleanup owner: leaf cohorts, final-output and shared-folder archive
  cleanup.
- **Damaged bundles.** A damaged, missing, linked or foreign receipt protects every bundle file plus the sibling
  derived contract. So does a changed or malformed manifest.
- **Refresh.** `refresh` re-evaluates every known bundle at the deletion boundary (manifest, receipt, retirement) and
  finds new bundles.
- **Retirement mechanism.** No new state file, writer or weaker re-implementation is added. Root lists an exact bundle
  in its job's record in the orchestrator-owned `data/state/first-try-cleanup-completion.json`:

  ```json
  "retired_automatic_input_bundles": [{"receipt": {"path", "sha256"}, "derived": {"path", "sha256"},
                                       "completion_plan": <that record's required_slot_plan, exactly>}]
  ```

  Discovery releases the bundle only when the cleanup owner's own `Store` is passed (`discover`/`refresh(...,
  store=store)`, as `output_archive` and `completed_artifact_cleanup` now do) and the existing store-aware proof
  succeeds at that moment. The proof is `output_archive.current_cleanup_binding` over the job's current slot
  transfers, which delegates to `first_try_cleanup.binding`. It checks:
  - authority and complete required membership
  - the current row, review and config
  - no pending first-try production
  - no reserved or unresolved transfer, unhandled event or active worker
  - exact cloud receipts

  The proof must return `technical_availability_complete: true` for that same `completion_plan`, and the receipt's
  job must match its pinned derived contract. A retired bundle still declares its originals, source draft and
  policy; it stops declaring only its disposable members. Retirement also needs a verified manifest: when the
  manifest is changed or malformed, nothing retires and every bundle file stays protected.
- **Fail-safe.** No `Store`, any proof failure, a stale plan, a changed row, review or receipt, a forged job, a
  partial entry or a non-technical binding releases nothing. `refresh` re-proves at the deletion boundary, and
  protection is only ever added within an invocation.
- **Tombstones.** Declarations persisted in archive tombstones or cleanup journals are released only under the same
  proof, when every declarer is an exactly retired bundle under a disposable `automatic-input-copies.*` field.
  Durable entries for originals, the source draft and policy carry `automatic-input-retained.*` and are never
  released this way, so generated copies are not retained forever and authentic inputs are never released.
- **Independent protection.** Originals, the source draft and policy stay protected by their own bundle even after it
  retires, as well as by any other active bundle or library declaration.
- **Pruning.** Retirement only removes protection. Deletion still goes through the existing owners. Exact-copy and
  obsolete cohorts do not prove job completion themselves, which is why retirement needs the completion proof
  first.

## Root adoption

See `AGENTS-and-template.PROPOSAL.md`. The code, template, AGENTS r130 entry and policy receipt are adopted together.
The policy receipt is written once through `state_patch.py`. It is immutable: changing its bytes makes replay of every
bound marked request fail closed. Root retires bundles at technical completion as described above.

## Limits

- Copies are not lossless original pixels. Normalized copies are not original colours. The native originals are
  unchanged and remain the identity authority.
- Provider handling of these sheet dimensions is untested. A rejected or uncertain call is reconciled and never
  retried automatically.
- A Pillow or LittleCMS version change makes replay fail closed, for native-strategy manifests too.
- Probing PNG EXIF may decode one original at a time. Peak memory is one native decode plus at most one capped
  canvas. The absolute ceiling is unmeasured.
- The exclusive lock is a file. A crash can leave it behind, and it then blocks that destination until root
  reconciles it.
- The existing scoped routes, their receipts and their CLI commands are unchanged. The standing policy never
  satisfies their per-job receipts (tested).
