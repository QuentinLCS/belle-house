# Exact source row exclusions (`source-row-exclusion-r1`)

Omits one exact workbook row that the user explicitly told us to skip. It is not a
filter by product, assignment or wording: any change to that row, the header or
the source identity holds the import instead of skipping.

Root adds records to `config/workflow.json` `source_row_exclusions` through
`scripts/state_patch.py`. Absent or `[]` keeps historical parser output unchanged.

## Record

| Key | Meaning |
|---|---|
| `revision` | `source-row-exclusion-r1` |
| `source_file_id`, `source_tab` | Must equal the config's current source |
| `source_row` | Sheet row number (data starts at 5) |
| `posting_date`, `slot` | Must agree with the bound row's date and `Post Slot` cells |
| `raw_header`, `raw_row` | Raw sheet cells before any Graphic Task / Production Mode projection, `normalize()`d, trailing empty cells trimmed |
| `raw_header_sha256`, `raw_row_sha256` | `read_schedule.fingerprint` of those arrays |
| `source_sha256_at_authorization` | Workbook hash when authorized; audit only, never compared |
| `authorization`, `reason` | The user's instruction and the reason code |
| `scope` | Optional free text |

Malformed records, extra keys and two records for one row fail validation.

## Behaviour

- Scoped reads apply only records whose `posting_date` is in `posting_dates`;
  other days are unaffected. Unscoped reads apply every record.
- The bound row is checked first, before date, assignment, Simon, category,
  real-footage or duplicate-slot checks. An exact match skips the row and appends
  to `skipped_source_rows` with the full raw proof and `mapped_job: false`. The
  date still counts as observed; no job, group or production mode is created.
- A different source/tab/header, a changed cell (whitespace included), a moved
  row or a deleted row raises `Row N: source row exclusion is stale (...)`.
- Unrelated edits elsewhere in the workbook do not invalidate an exact row.
- `skipped_source_rows` appears only when at least one record applies.

## Historical movement proofs

A `source-row-movement-r1` proof (`scripts/source_row_movement.py`) records no row
exclusions. Its frozen workbooks are therefore always re-derived without
`source_row_exclusions`. That was the context both enrolled hops were made in:
the first record is newer than both. A later record's row number can never be
matched against an older workbook's different row.

- Live and current reads (`read_schedule`, `snapshot`, `live_check`,
  `current_job`) still apply every configured record strictly.
- `propose` refuses a hop whose dates contain a record, because r1 cannot
  record it. Omit that date, as the fd47→b36 hop did for Oct 28.
- A proof that left out a row is never rescued by an exclusion: the
  recomputation differs and verification fails.
- The verification cache is keyed by proof hash and this parse context, so it
  ignores row exclusions but not other parser settings.

Recording exclusions inside a proof would need a separately reviewed proof
revision.

First use: Quentin's Oct 28 evening Nishane review row 131 (`f1b0fad9…`).
Tests: `tests/test_source_row_exclusions.py`,
`tests/test_source_row_movement_historical_context.py`.
