# Belle House creative production

A read-only schedule intake and human-reviewed image/video workflow. **Pilot cap: $30/month. No paid generation or Drive delivery is enabled yet.**

Start with [the workflow](docs/workflow.md), [the first perfume brief](docs/pilot-brief.md), and [reference catalogue](references/catalogue.md). Live client source data stays local and out of Git by default.

## Current local tools

Read the downloaded XLSM snapshot, without executing macros or writing to the source:

```sh
python3 scripts/read_schedule.py data/source/schedule-2026-09-27.xlsm --as-of 2026-09-27
```

Requires Python with `openpyxl` and `Pillow` from requirements.txt. On this machine the bundled interpreter is `/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3` and already has the dependency.

Outputs `data/queue.json` and `data/review-queue.md`. Repeated runs report added/changed/removed source briefs. This is a source queue, not an approval ledger; generation and upload integrations remain to be built. Do not edit source data to record progress.

## Decisions needed for the pilot

1. Confirm the sourced official 200 mL bottle matches store packaging at review. The logo is already sourced.
2. Direction and deliverable count (formats follow docs/export-specs.md).
3. Verified provider/account pricing within the $30 ceiling.
The year/month/week/day hierarchy is approved, including the year in month names. Final upload approval remains required.

Daily planning can run before these decisions; paid production cannot. Repository: https://github.com/QuentinLCS/belle-house (private personal account). Creative memory lives in memory/images and memory/videos. See docs/product-clarifications.md for authorized comments and the current connector permission blocker.

The daily check runs at 09:00 Vietnam time. Normal Friday planning targets the Monday ten days later; the first week (28 September–4 October) has an explicit one-time buffer exception. See config/workflow.json. `--normal-week` plans the buffered week alongside that exception; `--start` is inspection only and never grants a production exception.

One consolidated clarification comment per week, with wording composed once and cached. Personal connector identity/folder writes are verified; comment create/readback now also works, but its test is an unanchored file comment visible in Drive preview. Real problematic-cell attachment and reply roundtrip remain unverified; Quentin has since authorized native browser comments and daily reply checks; grouping and browser write persistence remain to verify. The manual comment access test is disabled by default and must never be scheduled.

## Source comparison review

Official bottle images, the website screenshot and the original Belle House Facebook logo are saved locally. See [automatic sourcing](docs/product-sources.md). Build the side-by-side review with:

```sh
python3 scripts/build_review.py data/state/bois-dargent-review.json --output outputs/reviews/bois-dargent-source-review.html
```

The review displays an empty candidate until generation, then the exact candidate hash. It does not grant approval.
