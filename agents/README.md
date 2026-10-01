# Belle House production sub-agents

Production runs as **one orchestrator plus focused sub-agents**, whatever model or tool runs it (Codex, Claude Code or another). The orchestrator follows [orchestrator.md](orchestrator.md). Each sub-agent receives one brief from [roles/](roles/) and only the rules that brief names, never the whole rulebook. That smaller context makes each role more accurate. Independent QA catches what a creator misses in its own work.

| Role | Runs | Brief |
|---|---|---|
| Reference scout | once per preflight | [roles/reference-scout.md](roles/reference-scout.md) |
| Product intake | per perfume | [roles/product-intake.md](roles/product-intake.md) |
| Scent assessor | per perfume | [roles/scent-assessor.md](roles/scent-assessor.md) |
| Celebrity researcher | per perfume | [roles/celebrity-researcher.md](roles/celebrity-researcher.md) |
| Art director | per perfume | [roles/art-director.md](roles/art-director.md) |
| Motion director | the day's one video perfume | [roles/motion-director.md](roles/motion-director.md) |
| Compositor | per perfume | [roles/compositor.md](roles/compositor.md) |
| Visual QA | per perfume, never the creator | [roles/visual-qa.md](roles/visual-qa.md) |
| Collection curator | weekly | [roles/collection-curator.md](roles/collection-curator.md) |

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

- **Codex:** `spawn_agent` with that message, `fork_turns: "none"`, a distinct `task_name` (`<role>-<job>`) and high reasoning for creative and QA roles. The `[agents]` setting allows 8 concurrent threads.
- **Claude Code:** the `belle-*` agents in `.claude/agents/` wrap these same briefs. Use the Agent tool with `subagent_type: belle-<role>` and the message above.
- **No sub-agent support:** run each brief as a separate pass in a fresh context, in the same order, loading only that brief. Never merge roles into one pass to save time.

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
