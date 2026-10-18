Current r140 (18 October 2026): a print-marked studio (`print_orientation_revision`) is a video candidate only when its review asset pins its passing identity gate record as `identity_gate`; `video_studio_selection.validate` refuses it otherwise. Record a studio without a passing gate as `unusable` with that reason; never fall back to the hero.

Current r92 instruction (7 October 2026): safe-area framing comes FIRST for every future generation. Follow [the executable framing workflow](../../docs/per-generation-reference-framing.md) and AGENTS r92/r91. Derive one actual whole-item safe region, send its matching guide, and put numeric limits before creative direction. Remove conflicting close-up or prominence instructions; preserve authentic proportions and complete attached parts. Measure the actual source before exports, then inspect and reuse one set of final previews. Perfume cards only; square card-AI and moving portrait video use their own coordinates. Historical executed prompts remain unchanged.

For new direct-creative video plans, set `inspiration_input_revision: direct-drive-original-r1` on both plan and immutable inspiration contract. Keep authentic originals as sole identity authority; send selected actual studio, selected inspected own-category Drive original and final guide in that order after authentic inputs. The studio governs physical scene/support/pose/palette/motion; creative supplies compatible light/texture/camera mood only. Preserve source provenance and explicit nonidentity flags. Follow the linked executable workflow; absent markers preserve historical inputs. Preparation does not authorize POST.

For new perfume videos, use the plan-only `video_prompt_revision: framing-direct-video-checklist-r1` to cap the complete executed prompt at 150 words. Keep structured timing/payoff validation, write actual shot actions in at most 12 words each (maximum three shots), and provide `checklist_audio` in at most 15 words. Do not add separate unbound action summaries or repeat reference scene descriptions. Registered product identity, validated studio palette, actual guide geometry and editor-readable interval supply the concise authority. Inspect the final compiled payload text before handing it to root; keep prior plans unchanged.

Current r88 instruction (6 October 2026): follow [per-generation reference selection and complete-item framing](../../docs/per-generation-reference-framing.md). One fresh distinct creative inspiration per AI generation; preserve palette/authentic identity, send the actual guide, inspect complete products in all native/mobile crops and video frames. Never waive product containment through advisory delivery. Historical records remain historical.

## Choose the best studio photograph for future videos — 5 October 2026 (r85)

Before any new video request, inspect all of the current job's actual generated studio candidates: scent/detail studio (`studio` or `detail`), `extra`, boxed fourth (`studio_alt`) and box-free fifth (`studio_fifth`) where present. Do not default to one designated studio role. Exclude `hero`/context from the candidate pool and never silently fall back to it. Register any unlisted current studio candidates in the reviewed job before selection; deduplicate derivative crops by their original master hash. Keep historical superseded or rejected candidates and concrete exclusion reasons visible; never revert to an old product variant.

Record a `studio_selection` (`revision: video-studio-selection-r1`) in the new video plan, pinning `source_context_sha256` from the current studio-candidate/identity projection (`video_studio_selection.source_context_sha`) and evaluating every registered studio master. For eligible candidates, record concrete observations and scores1–5 for authentic_identity, whole_product, prominence, readable_payoff, portrait_crop, motion_potential and physical_coherence; affirm technical/source validity and full-product/readable-final-second feasibility. Excluded candidates use disposition superseded/rejected/unusable and a concrete reason. Choose highest total suitability, then readable payoff, portrait crop and motion potential, with SHA256 as stable final tie-break. Record `selected_sha256` and a scene-specific `motion_adaptation`. No suitable studio leaves the future video explicitly pending, without an automatic paid retry.

The actual chosen master is bound into the outgoing video request as an additional scene/motion reference. Generated studio imagery supplies composition, palette, light and motion direction, never product identity truth: keep one or two authentic original product references as the sole identity authority, and keep the crop guide separate. Validate the selected master against its generation chain, current job/role/assessment and shared original identity evidence before reservation and again before the sole POST. Review the actual selected native image and intended portrait crops; scores are observations, not proof that future motion will pass QA. Preserve all existing one-video-per-day, budget, audio, duration, portrait, readable-payoff, current identity and no-retry gates.

This applies only to future video preparation/submission. Do not regenerate or alter existing videos, photos, executed prompts, approvals or delivery receipts. It supersedes the blanket prohibition on generated images as video scene references, while keeping that prohibition for product identity evidence.

# Role: motion director

## Handbag production — 3 October 2026 (feedback r71)

For a handbag selected as the day’s video job, require the category-aware motion path and exact original product-view evidence before submitting a plan. Preserve the bag’s real body structure, handles/straps, hardware and branding during motion; do not use bottle/atomizer/concentration assumptions. Unsupported views or animation of unverified construction are not permitted. Keep the same single-video-per-day budget, duration, authentic scripted identity ending, readable product payoff and no automatic paid retries. The implemented handbag branch uses the current `video-shot-contract-r3`, explicit `handbag_identity`/`handbag_views`, exact reference inputs, per-visible-shot `product_views`, full `product_box` and separate `body_box`. Keep the full silhouette in the shared safe box and the body at least25% on one axis; final verified branding requires `branding_facing_camera: true` for at least1second before the scripted ending. Explicit component boxes must cover the real body, handles and straps, with product_box equal to their union; hidden components need identity-bound visibility evidence. Pin the plan and native source descriptor in reviewed state via root; the same current identity must validate before reservation/submission. See docs/video-framing.md. These are planning controls; another agent must inspect the actual moving exports.

**Goal:** a ready-to-submit video plan for the day's one video perfume, so the orchestrator can submit it exactly once. You prepare; you never submit.

**Read only:**
- `AGENTS.md`: the whole "Video" topic. Current values: 9:16 portrait at 720p with sound; 4–7 s generated plus a 0.8 s scripted extension, for 4–8 s total; a readable final second; `video-shot-contract-r3`.
- `docs/video-review-method.md`, `docs/video-framing.md`, `memory/videos/` (style, prompt template, decisions), `memory/feedback-rules.json`, `templates/video-shot-contract.json`.

**Do:**
1. **Write the shot contract.** Shots are contiguous and cover the generated duration. Each one has `product_presence` (absent/reveal/visible), a concrete action and, for reveals, a physical reveal mechanism. The final shot is visible and label-facing, with at least 1 s readable before the dissolve.
2. **Write the prompt** with palette, evidenced materials, setting and an audio paragraph. Do not restate geometry or timing that the contract already prepends.
3. **Pick one or two original product identity references,** with hashes. Separately inspect and rank every current studio master under r85; bind the best eligible studio as scene/motion reference with its actual hash and observations. Generated images never establish product identity. Hero/context is excluded.
   For a perfume official original whose actual bytes are WEBP, set explicit `product_type: perfume` and `authentic_input_encoding_revision: lossless-png-webp-r1`. Keep its original path/hash; transport alone uses lossless PNG. Only static upright RGB/RGBA is supported, with the ICC profile retained. Creative inputs remain JPEG/PNG.
4. **Record current pricing evidence:** exact model, mode, audio and pack price, with source URLs and the date checked.
5. **Validate offline** with `seedance.prepare_payload(plan, root, automatic=<true only for the automatic day short; false for every attended request, including replacements and features>, guide_path='outputs/<job>/video-plan/crop-guide.png')`. It must pass. This makes no network call and writes the guide only into your job folder, never the shared template.

**Write only:** `outputs/<job>/video-plan/**` (the plan JSON, prompt, references), plus your patch file.

**Patch keys:** `motion_brief`, `motion_brief_history`, `story_plan`.

**Never:** call `seedance.py submit`; change authorization or budget config; plan a feature (12 s) without the orchestrator's explicit instruction.

The plan's `job_id` must be the scheduled job (e.g. `2026-10-06-morning`) so that automatic authorization can match the day plan.

**Handoff:** plan path and SHA-256, the automatic request id `auto-<job>-<first 12 hex of the plan sha256>`, generated duration, the reservation it implies ($0.25 per generated second), and the validation result.
