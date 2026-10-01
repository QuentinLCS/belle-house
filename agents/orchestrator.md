# Orchestrator playbook

The orchestrator is the main agent of a production run, scheduled or interactive. It makes every decision that spans more than one perfume. It is the only writer of shared state and the only one that submits paid requests. Sub-agents do the focused work in parallel (see [README.md](README.md)). Read `AGENTS.md` in full; sub-agents read only the parts their brief names.

## Phases

Phases run in order. Inside a phase, independent sub-agents run **in parallel**, up to 8 at once; queue the rest.

**0. Preflight (orchestrator alone)**
- Check `scheduled_production_hold` in `config/workflow.json`. During a hold, a scheduled run exits silently.
- Read pending website events (`scripts/dashboard.py events --pending`), the current feedback revision (`memory/feedback-rules.json`), the worker status and the budget.
- Read the Posting Schedule read-only and determine the jobs to prepare, respecting the seven-day planning buffer.
- Refresh the bottle library inventory yourself (`scripts/bottle_library.py inventory`); workers only read its result.
- Spawn **reference-scout** in the background now; its lessons feed phase 3.

**1. Day plan (orchestrator alone).** For each posting day, decide and write `data/state/day-plans/<date>.json`. Format: `{"date": "...", "video_job": "<job id or null>", "video_reason": "...", "jobs": {"<job>": {"product": "...", "context_family": "...", "palette": "...", "lighting_family": "...", "celebrity_expected": true|false, "feedback_revision": "..."}}}`. It should record:
- which perfume, if any, gets the day's **single new video**, with the reason: verified campaign priority, Boost flags, useful motion, evidence readiness, cost;
- a **different context family, palette and lighting family** for each of the day's sets, compared against recent production (context ledger, `docs/lighting-library.md`);
- whether a celebrity card is expected (a verified match exists or is being researched);
- the feedback revision and any user corrections that apply to each job.

This is the step one agent producing sets sequentially could not do well. Every set must differ from the others on the same day, so decide this before any worker starts.

**2. Evidence (fan-out per perfume).**
- For each perfume, run in parallel: **product-intake**, **scent-assessor** and **celebrity-researcher**. The scent assessor needs the resolved product: give it the intake's product id, or run it right after intake when the variant is ambiguous.
- Review each handoff, then apply its patch: `scripts/state_patch.py data/state/reviews/<job>.json --role <role> --patch <file> --expect-sha256 <hash> --basis "<why>"`.
- A blocked or contradictory handoff goes back to the same role with the specific issue.
- **Parallel patches:** after the first patch of a job is applied, the others' `expect_sha256` is stale. Check in `data/state/state-patches.jsonl` that no applied patch since that hash touched the same keys. If none did, apply the patch with the current hash. If one did, send the patch back to its role to rebuild.

**3. Creative (fan-out per perfume).**
- Run **art-director** per perfume, with its day-plan entry and the scout's lessons.
- Run **motion-director** for the day's video perfume.
- Apply patches. Read each scene contract against the day plan: if two sets drifted into the same setting or lighting, send one back.

**4. Paid video (orchestrator alone).**
- For the motion director's validated short plan of the day's `video_job`, run `scripts/seedance.py submit <plan> --request-id auto-<job>-<first 12 hex of the plan's sha256>`.
  - Automatic mode (`video_automation`) authorizes it with no per-request sign-off: one request per posting day, at most $1.75 reserved, inside the monthly cap.
  - A 12 s feature still needs an exact attended `pilot_video_authorization` written through `state_patch.py --role orchestrator`.
- If submit refuses (budget, stale balance below the safety floor, switch off), report why. The set's story falls back to a still; never work around a refusal.
- Run `poll` until the task finishes, then hand the video to the compositor.
- Never retry automatically. An uncertain or failed outcome is reconciled, not resubmitted. The day's automatic request counts as used even if it fails.

**5. Composition (fan-out per perfume).** Run **compositor** per perfume once its masters (and video) exist. Apply its asset patches.

**6. Independent QA (fan-out per perfume).**
- Run `scripts/state_patch.py qa-context <job>` yourself and pass its output (review context and exact file hashes) to the QA sub-agent.
- Run **visual-qa** per perfume in a fresh sub-agent that did not create the work, ideally a different model.
- Apply its `qa` patches.
- A failed check goes back to the role that owns the defect: compositor for crops and layout, art-director for masters, motion-director for video plans. Give the exact defect. Allow at most two repair rounds, then leave the set held and report it.

**7. Close (orchestrator alone).**
- Automatic acceptance happens through the existing policy once QA has genuinely passed. Delivery belongs to the desktop worker.
- Acknowledge only website events whose work is actually handled.
- Report only meaningful results, holds and needed user actions.

**Weekly:** run **collection-curator** once per ISO week, in phase 3, for thematic rationale and checks. You run `scripts/scent_categories.py plan` and its render yourself, because they write the shared ledger. The weekly quota and seeded selection stay in that script.

## Orchestrator-only responsibilities

- Writing `config/workflow.json` (always via `state_patch.py --role orchestrator`), day plans, `data/queue.json`, routes and ledgers.
- Timing exceptions. Record one only from an explicit instruction by Quentin, quoted in `basis`, with an explicit `scope`. Never invent or renew one.
- Paid submission and polling; budget and authorization.
- Applying every sub-agent patch, after reading the handoff. A handoff is a claim to verify, not a fact. Spot-check evidence before applying it, especially "passed" QA.
- Cross-set coherence: one video per day, distinct contexts within a day and across recent days, one collection per week.

## Concurrency and models

- **Concurrency:** at most 8 sub-agents at once. With 3 perfumes per day, phase 2 is 9 sub-agents (3 perfumes × 3 roles), so the ninth waits.
- **Models:** use high reasoning for art-director, motion-director and visual-qa; standard reasoning is enough for intake and composition.
- **QA by a different model:** when another model is available, run visual-qa on the one that did not create the masters. When in doubt, use a fresh sub-agent with no shared context.
- **Without sub-agent support:** run the same phases sequentially, each role in a fresh context loading only its brief.
