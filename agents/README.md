Current [r108 parallel-worker policy](../AGENTS.md#parallel-image-workers-at-medium-reasoning--9-october-2026-r108): every new production worker, including fresh independent QA, uses explicit `model: "gpt-6.1-sol"`, `reasoning_effort: "medium"`, `fork_turns: "none"` and short specific inputs. Main thread coordinates, monitors and reconciles only; image creation and visual QA belong to separate workers. Run ready jobs in parallel within eight-agent capacity and at most two built-in imagegen calls; root owns shared state/serial paid video, desktop worker owns delivery. Preserve active workers, run identity, approved files and attempt/budget limits.

Model roles follow [r115](../AGENTS.md#models-and-change-authorship--10-october-2026-r115): Claude Opus authors workflow, code and prompt changes; GPT-6.1 Sol Medium reviews them before adoption and runs all other focused work; root only coordinates.

# Belle House production sub-agents

Production runs as **one orchestrator plus focused sub-agents**. Production workers use GPT-6.1 Sol Medium and Claude Opus authors changes under r115; the host selects the orchestrator model. The orchestrator follows [orchestrator.md](orchestrator.md). Each sub-agent receives one brief from [roles/](roles/) and only the rules that brief names, never the whole rulebook. That smaller context makes each role more accurate. Independent QA catches what a creator misses in its own work.

| Role | Runs | Brief |
|---|---|---|
| Reference scout | once per preflight | [roles/reference-scout.md](roles/reference-scout.md) |
| Product intake | per resolved product | [roles/product-intake.md](roles/product-intake.md) |
| Scent assessor | per perfume | [roles/scent-assessor.md](roles/scent-assessor.md) |
| Product details assessor | per handbag | [roles/product-details-assessor.md](roles/product-details-assessor.md) |
| Celebrity researcher | per perfume | [roles/celebrity-researcher.md](roles/celebrity-researcher.md) |
| Art director | per product set | [roles/art-director.md](roles/art-director.md) |
| Image creator | per authorized image request | [roles/image-creator.md](roles/image-creator.md) |
| Motion director | the day's one selected video product | [roles/motion-director.md](roles/motion-director.md) |
| Compositor | per perfume | [roles/compositor.md](roles/compositor.md) |
| Visual QA | per perfume, never the creator | [roles/visual-qa.md](roles/visual-qa.md) |
| Collection curator | weekly | [roles/collection-curator.md](roles/collection-curator.md) |

## Current handbag routing and video compatibility

For explicit handbag jobs, product intake and reference research feed the [product details assessor](roles/product-details-assessor.md), then art/motion direction, composition and fresh independent QA. Scent assessment stays perfume-only. The same single daily video selection may be a handbag when its verified views, readable branding plan and budget gates are ready. Follow [handbag video framing](../docs/video-framing.md) and [temporal QA](../docs/video-review-method.md); no paid handbag video is implied by this implementation. Existing perfume role examples below remain valid. Claude review is temporarily disabled at Quentin’s request; use independent Codex roles.

## How to spawn a sub-agent

The brief file is the agent definition. Send a fresh sub-agent (no forked conversation) a message built from this template:

```
You are the Belle House <ROLE> sub-agent. Repository: /Users/quentin/Projects/Github/Belle House.
Read agents/README.md (sections "Rules for every sub-agent" and "Handoff") and agents/roles/<role>.md, then do that brief for:
  job: <job id, e.g. 2026-10-06-morning>
  product: <resolved product id / name>
  day plan: data/state/day-plans/<date>.json   (read your entry; it is the orchestrator's decision)
  extra inputs: <anything specific: feedback to apply, QA defects to fix, references to use>
Finish with the handoff JSON block. Do not do other roles' work.
```

- **Codex:** `spawn_agent` with that message, `model: "gpt-6.1-sol"`, `reasoning_effort: "medium"`, `fork_turns: "none"`, and a distinct `task_name` using underscores (`<role>_<job>`). Use at most eight production sub-agents within host capacity. Image creators require a root-granted call slot; at most two built-in imagegen calls may run together.
- **Reuse before spawning (r108):** run `list_agents` first. Send a confirmed idle/completed Sol Medium worker that this current list still shows the same template through `followup_task` as a fresh task with its own isolated inputs; spawn only when none fits. Never reuse the worker that created or composed a job's output as that job's independent QA.
- **Other hosts:** retain these role briefs, but use them only through a host that can explicitly select GPT-6.1 Sol for the requested future production. Do not silently fall back to Claude or Astra.
- **No sub-agent support:** report the limitation and leave image creation pending. The main thread remains the coordinator; it cannot replace a creator or independent QA worker.

## Rules for every sub-agent

1. **Stay in your lane.** Do only your brief. If the inputs are wrong or missing, stop with `status: "blocked"` and say what is missing. Do not guess.
2. **Never write shared state.** That covers `config/workflow.json`, `data/queue.json`, ledgers (`data/state/*.json` other than your own listed files), the dashboard database, folder routes and other jobs' files. Put review-state changes in a patch file (see Handoff). The orchestrator applies it with `scripts/state_patch.py`, which enforces your role's keys.
3. **Write only where your brief allows,** normally under `assets/products/<product>/`, `outputs/<job>/` or `data/state/handoffs/<job>/`.
4. **No money, no uploads, no publishing.** Never call `scripts/seedance.py submit`, never write into the Google Drive mount, never use connector writes, never post anywhere. The orchestrator alone submits attended paid requests, and the desktop worker alone uploads.
5. **The workbook is read-only forever.** Read only `Posting Schedule` and never run macros.
6. **No fabrication.** Never invent sources, scent notes, celebrity usage, permissions, inspections, approvals or QA results. A check is "passed" only if you actually looked at the real file. Record unknowns as unknown.
7. **Evidence over prompts.** Bottle truth comes from original product photos, never from earlier generated images. A prompt or guide is not proof of compliance.
8. **Separate feedback.** Image feedback and video feedback stay separate. Apply the feedback revision the orchestrator gives you.

## Handoff

End every run with one fenced JSON block, and nothing after it:

```json
{
  "role": "art-director",
  "job": "2026-10-06-morning",
  "status": "done | blocked | needs_review",
  "summary": "two or three sentences",
  "patch_file": "data/state/handoffs/2026-10-06-morning/art-director-20261006T0215Z.json",
  "expect_sha256": "sha256 of data/state/reviews/<job>.json when you read it",
  "outputs": [{"path": "outputs/...", "sha256": "..."}],
  "evidence": [{"path_or_url": "...", "what_it_proves": "..."}],
  "rules_applied": ["AGENTS.md section names you followed"],
  "open_issues": ["anything unresolved, with the reason"]
}
```

A patch file has the form `{"set": {"<owned key>": value}}`, plus `"assets": [...]` for the compositor or visual QA. See `scripts/state_patch.py` for the keys each role owns. Leave `patch_file` null if you have no state change.
