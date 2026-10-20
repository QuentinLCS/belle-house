> Historical record only. For current execution, model and delegation policy, follow [AGENTS.md](../../AGENTS.md#organization-workflow) and the organization workflow.

# AGENTS.md change log — photo provenance/QA fix, 1 October 2026

Previous file kept byte-for-byte: `docs/history/AGENTS-2026-10-01-pre-quality-fix.md`. A sentence-level check of all 1,138 previous sentences found every one still present except the three changed in place below.

## Changed sentences (in place)

1. **Photography → Distinct photographs within every set**
   - Old: "New scene contracts use revision scene-contract-r2 with set_variety for hero/studio/extra, each declaring setting, pose, viewpoint and framing."
   - New: scene-contract-r3 with typed axes, a comparison against the ISO-week context ledger, and typed reasons for repetition. The following "The validator catches declared repetition; …" sentence is unchanged.
2. **Photography → Bound scene lighting and reference checks**
   - Old: "Run image_set_direction.validate_scene_contract before generation and bind the same scene_contract in composition specs; the renderer rejects changed evidence and placeholders."
   - New: `image_request.py` prepare/bind, plus the compositor chain check for per-asset, `notes_source` and pairing masters.
   - The old claim was false for the per-asset contract shape used in production. The renderer validated only a top-level key. This is reproduced by `tests/test_image_provenance.py::CompositorRegressionTests`.
3. **Video → Video composition and timing correction**
   - Old: "Do not silently call a failed shot compliant, drop formats, or make a paid retry."
   - New: record creative_deviations, never call a deviating shot achieved, never silently drop formats, never make a paid retry.
   - This aligns with feedback r44.

## Extended sentence

**Photography → Coherent palette … feedback r19.** The sentence "Other views may be oblique, …" is kept verbatim. Appended to it: no role owns a pose; rotate which role is upright, overhead or supported between sets.

## Added sections (newest first in their topic)

- **Photography → "Week-wide diversity, bound requests and observed photo QA"** (feedback r43–r45). It carries the r45 rule text from `memory/feedback-rules.json` and the enforcement chain.
- **Video → "Shot-plan deviations are advisory"** (feedback r44). The text is verbatim from `docs/video-review-method.md` / `memory/feedback-rules.json`.
- **Current values table:** two rows, "Product-photo provenance and QA" and "Video shot plan".

## Copies reconciled with the same sentence edits

`docs/current-production-contract.md`, `docs/workflow.md`, `docs/lighting-library.md`, `docs/generation-inputs.md`, `memory/images/style.md`, `memory/images/prompt-template.md`.

`memory/feedback-rules.json` and the `decisions.jsonl` files are root-owned and were not edited.

## Final alignment additions (1 October 2026, root review A10 and items 2–3)

Additions only; no existing sentence removed.

- "Studio roles vary within the studio", tooling paragraph: appended the `distinct_photographic_execution` sentence (any role, at least two concrete non-palette `changes`, not an exemption, observed week comparison still judges).
- "Week-wide diversity, bound requests and observed photo QA", Release list: added a third case for new deterministic derivatives of a registry-authorized historical master (same job and source photograph, derivation receipt, fresh observed QA with `legacy_master: true`, no invented request).

## Follow-up — 2 October 2026, feedback r47

Tightened the existing studio-diversity section in place: a support-shape/material swap alone is insufficient when the visible arrangement repeats. Added orchestrator-owned observed cluster counts and a third-photo sheet including retained/legacy masters; per-set roles verify shared evidence. Recent delivered examples have an explicit coverage boundary. Existing studio roles, centring and usable-base delivery remain. Evidence and remaining six-photo shortlist: `~/.codex/task-evidence/belle-house-release-20261002/third-photo-audit.json`.

This follow-up also updated the root-owned image feedback registry and image decision log; the earlier statement that these were not edited describes the earlier pass only. At the close of that planning pass, the r47 shortlist was ungenerated (all roles `extra`); subsequent production is recorded under `outputs/third-r47/completion-report.json`:

- `2026-10-07-evening`: Chanel Chance.
- `2026-10-07-morning--hermes-osmanthe-yunnan`: Hermes Osmanthe Yunnan.
- `2026-10-05-midday--jean-paul-gaultier-scandal`: Jean Paul Gaultier Scandal.
- `2026-10-08-morning`: Baccarat Rouge 540.
- `2026-10-07-morning--hermes-rose-ikebana`: Hermes Rose Ikebana.
- `2026-10-08-evening`: Miss Dior.
