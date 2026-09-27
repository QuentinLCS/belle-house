# Belle House creative studio

Local review website, read-only schedule intake, and a human-reviewed image/video workflow. Pilot cap **$30/month**; paid generation and Drive upload integration are not enabled.

Open http://127.0.0.1:8767/ . The previous review-page URL also opens the interactive studio.

```sh
python3 -m pip install -r requirements.txt
python3 scripts/dashboard.py serve --port 8767
```

Use the bundled Python runtime on this machine if needed: `/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3`. `ffprobe` validates final video duration and dimensions.

The website saves picks, passes and optional comments on actual drafts in a local SQLite database. Creative direction is inferred from project-local review history, separately for images and video. The daily 09:00 Vietnam preflight consumes these decisions. Final approval binds files and destination and is unavailable until the required set is ready. See [dashboard documentation](docs/dashboard.md).

Each perfume set: 3:4 hero, two 1:1 supporting cards, optional fourth existing image, and required 9:16 story video under five seconds. Official campaigns and original creator portfolios first, generation for gaps; see docs/reference-sources.md. Vague names allow a persistent choice among matching variants. Automatic spreadsheet comments and reply polling are cancelled.

Start with [active generation inputs](docs/generation-inputs.md). Read [workflow](docs/workflow.md), [pilot brief](docs/pilot-brief.md), [sources](docs/product-sources.md) and [export sizes](docs/export-specs.md). Project-only image and video memory lives in `memory/`. Raw workbook, local evidence, review database and generated assets stay ignored.

The private personal repository is https://github.com/QuentinLCS/belle-house. Legacy Drive folders and the source workbook remain unchanged.
