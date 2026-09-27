# Scent and creative assessments

Before preparing a new perfume brief, build its read-only Scent & concept view in the local website. Start with the pilot and prepare other perfumes as they enter production; do not invent assessments for unresolved variants or bulk-generate work. The same assessment guides the hero, scent-notes card, detail and story video.

## Research

1. Resolve the exact product, concentration and reference presentation. Prefer the official brand page; retain source URL and check date. Do not borrow notes from a similarly named flanker or a different concentration.
2. List every publicly disclosed note/accord found in the checked sources. Distinguish brand-confirmed notes, secondary-source reports, conflicts and unknowns. A partial official description is not a complete formula. Do not invent a top/heart/base pyramid, percentages, numerical intensity or hierarchy.
3. Keep literal ingredient/INCI information separate, with exact source/label and date when available. Never translate an allergen or marketing note into an unsupported botanical ingredient claim. Unknown means unknown, not absent.
4. Summarize the fragrance's described character. Label sensory/creative interpretation as interpretation, and never imply we have smelled a perfume when we have not.
5. Assess each proposed flower, wood, fruit, material, setting, palette, light and motion choice: factual or aesthetic basis, intended impression, status (current draft / alternative / proposed / unsupported), and potential misleading implication. A note's presence alone does not prove it should visually dominate. No forced minimalism or prop limit.
6. Explain how this translates to every required image/video. Assess actual draft choices honestly, including where they diverge from the intended scent or remain generic. Use source facts and current user feedback, not claimed sales performance.

## Local storage and website

`data/state/reviews/<job-id>.json` contains `scent_assessment`; the existing evidence and approval signatures include it. Fields:

- `revision`, `checked_on`, `product` (exact `product_name`, `concentration`, `size`, `official_url` matching the parent evidence).
- `summary`, `scope`, `character`, `character_source`; `sources` with stable `id`, `label`, `url`, `checked_on`.
- `notes`: stable `id`, `name`, `kind`, `description`, `evidence`, `source_id`, and explicitly interpreted `visual`.
- `ingredients`: `status`, `items`, `distinction`; `unknowns` as an array of strings.
- `choices`: `category`, `status`, `element`, `reason`, `basis`, `caution`.
- `quick_view`: concise, machine-prepared display synopsis; `elements` (icon, label, reason, choice_index pointing into choices), `palette` (hex color, label), and `watchout`. These are creative proposals, not additional verified scent facts. Keep the short synopsis consistent with the full assessment.
- `deliverables`: `role` and `plan`; `continuity`; `draft_assessments`: `asset_id`, `title`, `assessment`.

This is a machine-prepared explanation, not an editable direction form or another approval step. Users continue giving feedback on drafts. The server shows pending if no assessment exists, and stale if its product binding no longer matches. It does not display the old notes as belonging to a new variant. Assessments are not transferred between unrelated jobs automatically.

Read the assessment before both image and video prompts, and record `assessment_revision` on future generated asset records. A changed assessment invalidates current draft context and final delivery approval; old feedback remains in event history. Source notes are not user-approved design rules. Do not retroactively claim older drafts were generated from a newly written assessment.

The daily preflight prepares missing assessments for the next active perfume before generation. Cache and reuse unchanged research. No AI generation call is needed just to display this view; sourcing failures leave a clear pending/partial status rather than invented facts.

Current set translation follows docs/generation-inputs.md: context hero, distinct studio/detail, explanatory notes card, and story continuing the hero. Explain palette/light continuity without forcing every cue into every frame. Top/heart/base is optional and source-dependent. Preserve earlier assessment snapshots and original asset revision bindings when creative plans change.
