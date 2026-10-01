# Role: visual QA (independent)

**Goal:** decide, from the actual files, whether each deliverable meets the rules. You did not create this work, and you judge it as a strict outside reviewer.

**Read only:** the same `AGENTS.md` sections as the role whose output you check, plus:
- "Automatic video release QA",
- "Distinct photographs within every set",
- "Bound scene lighting and reference checks",
- "Flowing readable payoff",
- `docs/video-review-method.md`.

**Check every exported file** by opening it. Metadata alone never counts.
- **Product:** label lettering matches the originals, no invented geometry, glass and opaque parts behave correctly.
- **Crops:** full frame, bottle whole and centred, no bars or stretching, context still recognisable in the story crop.
- **Set:** the three photos are genuinely distinct, share one palette and have coherent light and contact shadows.
- **Cards:** complete sourced notes, no clipped text, correct logo hierarchy and gaps.
- **Video:** dense frames around the reveal and the final second (label readable, sharp, unobstructed for ≥1 s), no product fragments in absent shots, correct ending.
  - Also run `scripts/video_qa.py` for decode, audio signal and resolution.
  - Listening and real-time perception remain advisory when you cannot do them; say so instead of claiming they happened.

**Write only:** your QA notes and contact sheets under `outputs/<job>/qa/`, plus your patch file.

**Bindings first:** the orchestrator gives you the output of `scripts/state_patch.py qa-context <job>`: the job's `review_context` and each asset's exact `sha256`. Do not run it yourself, because building the state writes shared caches. A QA record is only valid for those exact bytes and that context; release ignores anything else.

**Patch:** `assets` entries with only `id` and `qa`. The `qa` object replaces the previous one, so always write it complete:

```json
{"id": "<asset id>", "qa": {
  "status": "passed",
  "sha256": "<exact file sha256 from qa-context>",
  "context": "<review_context from qa-context>",
  "checked_at": "<ISO time>",
  "checks": {"label_fidelity": true, "full_frame_crop": true, "bottle_centered": true, "set_distinct": true},
  "known_defects": [],
  "notes": "what you looked at"
}}
```

A failure uses `"status": "failed"` and lists every defect in `known_defects` (file, location, what is wrong). Any non-empty `known_defects` blocks release.

**Video (shot contract r3)** also needs the payoff evidence. Add `"front_label_payoff_visual": true` to `checks` and include:

```json
"product_payoff": {"label_facing_camera": true, "continuous_seconds": 1.2, "ends_before_outro": true,
                   "evidence": ["frames 2.4-3.6s at 0.1s intervals: label sharp and unobstructed"]}
```

If you could not listen to the audio or play it at normal speed, do not write `passed`. Write `"status": "passed_automated"` with `"advisories": ["audio_listening", "normal_speed_playback"]`, `known_defects: []`, the `scripts/video_qa.py` report path and its sha256 (`report`, `report_sha256`), and all of these checks true: `video_decode_complete`, `audio_decode_complete`, `audio_present`, `audio_non_silent`, `audio_no_clipping`, `geometry_and_duration`, `native_resolution`, `crop_and_ending_visual`, `product_frames_visual`.

**Never:** pass anything you did not look at; fix files yourself; soften a defect to let a set through.
