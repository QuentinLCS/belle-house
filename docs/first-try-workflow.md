# First-try production and delivery

The permanent default is one generation per ordinary photograph, no automatic repair/retry, immediate deterministic export and advisory upload of every renderable required format. Preserve five photographs, seven ordinary profiles each, both perfume-only fixed cards, direct originals, palette and generation framing goals. Existing versions remain current for this run. A new unbound ordinary preparation/preflight requires `first_try_workflow_revision: first-try-workflow-r1`; an existing binding for that job/role requires a pinned `explicit-additional-generation-r1` authority naming exact job/role, `explicit_user_request: true` and the user's authorization basis. Bound historical replay keeps its bytes. Root retains `data/state/first-try-generation-attempts.json` (`revision: first-try-generation-attempts-r1`, `attempts` list). Every dispatch row names exact `job`, `role`, `request_id` and `status`; root registers `authorized` before unbound preflight, then records `attempted` immediately before the external call. Failed/uncertain/completed attempts stay recorded after output cleanup. Preflight accepts only the one currently authorized request; an additional user authority is bounded to one exact `request_id` with `additional_attempts: 1` and cannot authorize another ID or reuse a prior consumed request. Root writes this registry through `state_patch.py`, never the image worker. Reconcile uncertain calls; preflight is not permission to resubmit.

Use the durable generic `first_try_image_exports.py` for genuine source crops/fixed cards. `first_try_video_exports.py` currently supports only the six explicitly inventoried existing-video derivatives in this run; do not claim a generic future video export route until it is generalized. Existing supported video preparation/branding and the no-automatic-paid-retry rule remain. Retain actual defects and failed QA; no new visual approval is required. Do not fabricate protected bounds, identity or a pass.

Root constructs an immutable `first-try-delivery-manifest-r1` with `authorization: {path, sha256}` pinning the durable [user authority](first-try-delivery-authorization.json), and `exports`. Each export retains `asset_id`, exact `job`, `role`, `export_profile`, `slot`, finished project-output `path`, `sha256`, `bytes`, original `source: {path, sha256}`, image `generation_binding` or video `source_binding`, naming metadata (optionally under `asset`), `known_defects`, truthful `qa_status`, and `quality_pass_claimed: false`. Retain original QA/provenance descriptors separately. Card naming includes its source photo variant and layout; video source binding includes the existing paid provider task and input plan. Do not regenerate to populate a missing derivative.

`first_try_delivery.validate_manifest(store, path)` performs technical intake once; `first_try_delivery.publish(store, path, desktop_lock=existing_lock)` is root/desktop-only. It verifies source provenance, current effective production/live row/assignment, exact owned destination, naming, decodable bytes and the user authority. It uses existing desktop planning, preimage/file-ID preservation, journal, write and local byte readback. It does not claim source/output QA passes or cloud completion. Root enrolls `{revision: first-try-delivery-enrollment-r1, manifest: {path, sha256}}` at `data/state/first-try-delivery-pending.json` through the existing locked state process. Normal desktop `tick` discovers and publishes that manifest; attended `desktop_delivery.py first-try-delivery --request <manifest>` uses the same lock. Keep immutable manifests and receipts under data/state or retained task evidence, not only a disposable outputs folder. Update/retire enrollment after remote reconciliation; never blindly retry an uncertain transfer.

Cloud readback remains separate. Complete exact current required slot coverage, including advisory versions, permits the existing local final-only cleanup after cloud verification and no active work; required inputs/receipts remain. An undecodable or unavailable member stays explicitly missing and never creates a generation authorization.

## Resume after technical delivery

Before deciding that old failed source QA or deleted local media is new work, the orchestrator checks exact technical availability. Before cleanup, `first_try_cleanup.binding(store, job, current_slot_transfers, cfg, raw_job)` consumes root's complete required-slot plan, current source identity and all exact cloud-verified current receipts. After cleanup, `output_archive.archived_view(store, raw_job)` runs before dashboard quality evaluation and preserves the technical-complete snapshot. An unchanged removed snapshot is delivered history; local absence is intentional. `quality_pass_claimed: false` and known defects remain independent of availability. The normal desktop tick cleans eligible outputs before its quality checks and contains no image/provider-generation call. Neither missing completion evidence nor changed feedback is automatic retry authority; reconcile cloud/identity or require an explicit new production instruction.

Normal desktop `tick`, when the exact first-try completion enrollment exists, scopes final-only cleanup to current enrolled/root-registered jobs with no active production. It skips unchanged complete removed archives within that exact enrolled cohort before cleanup (including an already-cloud-verified legacy complete snapshot), never passes an empty scope as "all historical transfers", and returns a technical-completion checkpoint without re-entering the legacy broad quality pipeline. Active or unenrolled jobs remain untouched; a new root-enrolled first-try publish manifest keeps priority. The explicit attended cleanup command retains its historical broader scope when deliberately requested.


## Completed local artifacts (r114)

Before claiming a run complete, root registers its job-owned disposable artifact
locations and exact leaf manifests, including external task-evidence roots. This
is enrolled cleanup, not a blind filesystem scanner. Keep source workbook,
reusable authentic originals/libraries, code/config, the persistent generation
attempt registry and active/undelivered inputs. Missing discarded masters never
authorize regeneration. Detailed completed requests, previews and traces can be
deleted after retaining the small job/slot/hash/remote-ID/attempt tombstone.

Root writes `data/state/completed-artifact-cleanup-pending.json` through
`state_patch.py` with `revision: completed-artifact-cleanup-enrollment-r1`,
`root_registered: true`, the cleanup `authorization` path/hash,
`registered_roots` (explicit absolute directories), and `cohorts` containing
`manifest: {path, sha256}` and a unique project-state `journal` path under
`data/state/cleanup-retained-receipts/`. The exact manifests carry each leaf's
path, SHA256 (or one executor hash for an obsolete nonmedia trace), size,
device/inode/mtime/ctime and compact completion basis. Completed-job cohorts
name all owners and pinned complete required-slot proofs; downloaded duplicates
use their exact cloud-verified transfer IDs without requiring a mixed folder to
be wholly complete. Unknown ownership, active dependencies and unregistered
roots stay untouched. Cloud files are never deleted by this local route.

The normal locked desktop CLI gives new first-try delivery enrollment priority,
then calls `completed_artifact_cleanup.run_pending(store, lock)`. It hashes each
existing leaf once, checks current cloud receipt rows and open-file/stat identity,
fsyncs compact tombstones before exact unlink, and can resume interruptions.
Job receipts are stored once per cohort, rather than repeated for each file.
Completed cohort journal checkpoints make later ticks cheap and let normal
processing continue; root retires the pending enrollment when appropriate.
Cleanup holds are local status, not upload failure or regeneration authority.
Without a completion enrollment, final-only cleanup does not invoke historical
quality/render pipelines. Explicit attended broader cleanup remains separate.

The current executor protects canonical dashboard/queue/review/archive/attempt
state; pruning those records needs their functioning compact replacement first.
Do not enroll current canonical state merely because its job media was delivered.
