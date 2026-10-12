Current [r108 parallel-worker policy](../AGENTS.md#parallel-image-workers-at-medium-reasoning--9-october-2026-r108): every new production worker, including fresh independent QA, uses explicit `model: "gpt-6.1-sol"`, `reasoning_effort: "medium"`, `fork_turns: "none"` and short specific inputs. Main thread coordinates, monitors and reconciles only; image creation and visual QA belong to separate workers. Run ready jobs in parallel within eight-agent capacity and at most two built-in imagegen calls; root owns shared state/serial paid video, desktop worker owns delivery. Preserve active workers, run identity, approved files and attempt/budget limits.

Scheduled runs are standing authority for every `planning.weeks` entry (normal target, active exceptions, active root-enrolled batches), from `remaining_from` with no catch-up; interactive runs stay narrowed to explicitly named jobs/dates. Release timing is unchanged ([AGENTS r123](../AGENTS.md#rolling-scheduled-production-weeks--12-october-2026-r123)).

## Supervised production week — 28 September 2026

Quentin requests skipping the Monday 28 September automatic production run and supervising generation this week. Scheduled production preflights must silently skip all work before **5 October 2026 at 09:00 Asia/Ho_Chi_Minh**. Interactive generation with Quentin remains available. From that date, resume normal scheduled preflights subject to existing generation readiness, budget and delivery controls; do not bulk catch up skipped runs or regenerate completed Monday work. This temporary hold does not disable automatic acceptance or the separate desktop delivery worker for finished QA-passed files. The hold is saved in `config/workflow.json` under `scheduled_production_hold` and in the existing Codex preflight prompt.

## Automatic video release QA — 28 September 2026

The uploader must handle completed videos without an extra approval or an unavailable listening step silently holding the set. `scripts/video_qa.py` decodes each exact final file and measures audio signal, clipping and native resolution. Combine this with actual ordered-frame/product/crop/ending inspection and verified duration/geometry. Record `passed_automated` only with every required check, exact file/context hashes and the report hash. When audio listening or real-time playback perception is unavailable, explicitly retain those limitations as advisories; do not claim they occurred or that signal checks establish sound fit/synchronization. Any known defect, failed/missing technical or visual check, rejection/comment, changed bytes/context, invalid destination or timing remains blocking. This narrowly supersedes older mandatory-listening release holds in automatic mode; it does not weaken reference analysis or authorize paid retries. The scheduled desktop worker alone performs release, with its normal Mac notification and separate cloud status.

## Automatic uploads without AI — latest 28 September 2026

Quentin explicitly requested automatic upload of all current finished deliverables, including every format and revised bytes. `scripts/desktop_delivery.py` now owns release through the personal Google Drive desktop mount; no AI, browser or connector write is needed per upload. The local LaunchAgent checks every minute, independent of the review website. Read docs/desktop-delivery.md and the current worker status for actual installation/run evidence. Do not confuse configured code with a completed cloud upload.

Only accepted, QA-passed current exports are released; internal files, sources, credentials and rejected attempts remain local. Preserve the seven-day daily release policy and explicit current Monday onboarding exception. Check the source schedule read-only, all folder IDs and exact hashes. Replace existing bytes without changing their file identity; retain local reservations/backups and stop on uncertain changes. Local `handed_to_drive` and remote `cloud_verified` are separate. Google Drive must be running and syncing; the Mac must be awake. New perfume routes require a bound verified folder chain before release. Do not use the old connector write path alongside this worker. This supersedes statements that every upload requires an active Codex run or that no deterministic release worker exists. Generation automation remains separate.

## Automatic acceptance after QA — latest 28 September 2026

Quentin explicitly instructed: “no need to approve, as i said earlier i want an auto approval from now on”. Manual Pick and delivery approval are no longer required. The configured `auto_accept_after_qa` mode records policy acceptance immediately after a complete nominated current set passes exact-file QA, source checks, valid-format and destination checks, without inventing human votes. A current rejection/comment or pending feedback holds acceptance; changed hashes/context invalidate it. The earlier 24-hour window and pilot-manual-only requirements are superseded for this mode.

Acceptance readiness is separate from worker availability. The local evaluator may accept and queue files during an active run while `worker_ready` remains false. `dashboard.py automation-tick` persists this decision and its exact scope; the website exposes the status and an off switch. It does not make an always-on generation/uploader service exist. Revalidate policy, QA, hashes, feedback and destination at actual release. Budget limits, no paid retries, seven-day delivery timing and explicit onboarding exceptions remain. Do not upload merely because acceptance occurred. Manual approval remains available when automatic acceptance is off.

> Current operational summary: [current-production-contract.md](current-production-contract.md). Read it before the historical sections below.

## Drive delivery integration — latest 27 September 2026

Original padded full-year folder names are restored. Website approval now atomically queues exact selected files. `scripts/drive_delivery.py` provides a durable personal-connector upload protocol: fresh identity/ancestry checks, immutable byte snapshots, pre-POST reservations, no uncertain retries, per-file metadata receipts and dashboard status. The attended Bois d’Argent pilot has five verified uploads. The website is not a standalone background uploader; general scheduled release and autonomous production remain disabled. See docs/drive-delivery.md. This supersedes earlier statements that no upload adapter or queue exists, not the approval/timing/budget constraints.

# Future opt-out automation

Quentin requested this on 27 September 2026, after the initial manual-review pilot. It supersedes the permanent manual-only approval policy **only after the workflow is approved and automation is explicitly enabled**. The pilot remains manual and the switch is OFF.

The website's Production status panel contains the on/off control. Enabling is blocked until `config/workflow.json automation_policy.workflow_approved` and `worker_ready` are true. Do not set workflow approval without Quentin's explicit decision; do not mark workers ready before end-to-end verification. Disabling always remains available and invalidates policy acceptances.

A default 24-hour review window starts when a finished set has verified sources/rights, a destination, valid formats, and technical/temporal QA bound to each current file hash and review context. The 24 hours is an implementation default, not a duration Quentin specifically chose. Unchanged sets can receive **policy acceptance**, never a forged human vote, after the deadline. A rejection, any current-file comment, pending feedback, failed QA, or changed source/files/destination holds the set or restarts its window. History remains intact. `scripts/dashboard.py automation-tick` evaluates this policy transactionally and records timers/acceptances separately from human decisions. Re-evaluate immediately before any future external action.

Policy acceptance does not mean immediate upload. Keep one persisted randomized daily release time, at least 168 hours before posting, and verify identity, destination, hashes, route and duplicate receipts at release. If the review window cannot finish before the delivery deadline, hold; never shorten it silently. No Facebook publishing. No source workbook writes/comments.

The evaluator and switch are implemented. Autonomous image-generation, production orchestration and Drive upload adapters are **not connected**; `worker_ready` stays false. This is not an always-on production service. Daily preflight can run the evaluator; it cannot claim generation or delivery that did not occur. The policy switch is intentionally unavailable until these prerequisites are completed. No extra recurring automation was created.

Budget controls stay independent: $30/month videos, $20 planned plus $10 protected buffer, no automatic paid retries, no purchases. Silence does not authorize exceeding these controls. The built-in ChatGPT image tool is not a background API endpoint.

## Selected delivery candidates

The evaluator now checks `delivery_ready` and every `delivery_assets` entry, including picked drafts. Manual file approval can be recorded while source checks are pending, but it does not start a policy timer or allow upload. Missing exact-hash QA still blocks policy acceptance. Do not use `can_approve` as an upload-ready signal.
