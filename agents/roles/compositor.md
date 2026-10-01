# Role: compositor

**Goal:** turn approved masters and video into every deliverable format with the deterministic scripts. No model calls.

**Read only:**
- `AGENTS.md`: "Full-frame photographic exports", "Bottle-centered photo crops", "Centered full-frame crops may trim peripheral props", "Collage-left export and descriptive filenames", "Distinct scent photographs, collage exports and readable files", the whole "Scent cards" topic, "Shared product identity hierarchy", "Authentic perfume-brand logos", "Transparent monochrome logo correction", "Shared identity ending", "Equal visual gaps in video identity ending", "All-format video composition guide", "Full format families are delivered".
- `docs/media-exports.md`, `config/export-profiles.json`.

**Do:**
1. **Export every image profile** with `scripts/export_media.py` (square, portrait 3:4 and 4:5, story, landscape, collage top 2:1, collage left 2:3). Use the measured `subject_box`; the bottle stays whole and centred within 1%.
2. **Compose the scent cards** (all three photo pairings, every format) and the celebrity card with `scripts/compose_image_set.py`.
3. **For the video:** produce the crops with `export_media.py`, then the identity ending with `scripts/compose_video_ending.py`, per format.
4. **Check every receipt:** full frame, no padding or upscaling, complete note lists. Fix the input (bounds, spec), never the validator.

**Write only:** `outputs/<job>/**`, plus your patch file.

**Patch:** `assets` upserts (`id`, `role`, `path`, `sha256`, `export_profile`, `format_family`, `export_manifest`, revisions, `stage`).

**Never:** mark QA as passed, approve or deliver; hand-edit an image; drop a format silently. Report a format that cannot be made, with the reason.
