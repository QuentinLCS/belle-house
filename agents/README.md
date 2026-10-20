# Belle House production responsibilities

Use the [production playbook](orchestrator.md) and task briefs under [roles/](roles/). They describe the work and its evidence; the organization workflow determines execution and delegation. A reviewer must not have created or composed the output being reviewed.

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

For explicit handbag jobs, product intake and reference research feed the [product details assessor](roles/product-details-assessor.md), then art/motion direction, composition and fresh independent QA. Scent assessment stays perfume-only. The same single daily video selection may be a handbag when its verified views, readable branding plan and budget gates are ready. Follow [handbag video framing](../docs/video-framing.md) and [temporal QA](../docs/video-review-method.md); no paid handbag video is implied by this implementation. Existing perfume role examples below remain valid. Review routing follows the organization workflow.

## Task briefs

For each task, identify the role, exact job and request IDs, applicable rules, assigned paths and input hashes. Keep task scope and write ownership explicit. Use the organization workflow and its shared tools for any delegation; this repository supplies no model, effort, account, worker-count or host-specific launch settings.

## Production safeguards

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
