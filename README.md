# Belle House creative production

A read-only schedule intake and human-reviewed image/video workflow. **Pilot cap: $30/month. No paid generation or Drive delivery is enabled yet.**

Start with [the workflow](docs/workflow.md), [the first perfume brief](docs/pilot-brief.md), and [reference catalogue](references/catalogue.md). Live client source data stays local and out of Git by default.

## Current local tools

Read the downloaded XLSM snapshot, without executing macros or writing to the source:

```sh
python3 scripts/read_schedule.py data/source/schedule-2026-09-27.xlsm --start 2026-09-28
```

Requires Python and `openpyxl` from requirements.txt. On this machine the bundled interpreter is `/Users/quentin/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3` and already has the dependency.

Outputs `data/queue.json` and `data/review-queue.md`. Repeated runs report added/changed/removed source briefs. This is a source queue, not an approval ledger; generation and upload integrations remain to be built. Do not edit source data to record progress.

## Decisions needed for the pilot

1. Verified product bottle/variant and original Belle House logo.
2. Direction and deliverable count (formats follow docs/export-specs.md).
3. Verified provider/account pricing within the $30 ceiling.
4. Choose the proposed year/month/week/day hierarchy; final upload approval remains required.

Daily planning can run before these decisions; paid production cannot. Repository: https://github.com/QuentinLCS/belle-house (private personal account). Creative memory lives in memory/images and memory/videos. See docs/product-clarifications.md for authorized comments and the current connector permission blocker.
