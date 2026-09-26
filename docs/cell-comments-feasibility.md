> ARCHIVED WORKFLOW: Quentin cancelled automatic comments, tests and reply monitoring on 27 September 2026. Preserve history only. Do not execute the earlier procedures below. Use the local dashboard instead.

# Native cell comments: API feasibility, 27 September 2026

## Correction to the earlier investigation

Google now documents a **developer-preview Google Sheets comments API**. The limitation is not that every Google API lacks native cell comments. The existing Drive comment tool cannot create the required native anchors, and the project's current source is an XLSM rather than a native Sheet.

Primary documentation:
- https://developers.google.com/workspace/sheets/api/guides/comments (updated 2026-09-03)
- https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/request#InsertCommentRequest
- https://developers.google.com/workspace/preview
- https://developers.google.com/workspace/drive/api/guides/manage-comments
- https://support.google.com/docs/answer/9406611

## Verified capabilities and limits

- Sheets `batchUpdate` accepts `insertComment` with plain-text `content` and a real `GridCoordinate` (`sheetId`, zero-based row and column). This is different from a custom Drive anchor.
- Sheets `get` with `commentsViewMode=COMMENTS_VIEW_MODE_INCLUDED` returns comment threads/replies plus `sheets.commentAnchors`. Restrict reads to Posting Schedule. Sheets also documents reply/update/delete operations.
- Verify `commentUpdateState=ALL_SAVED` and separately read back the exact comment, its anchor and content. HTTP success alone is insufficient because comment persistence can fail separately.
- Insertion accepts **one coordinate**, not several disjoint cells. One weekly thread cannot automatically attach to D33, D34 and D40 through this documented method. Quentin must choose a compromise if this route becomes usable: per-problem-cell comments in one weekly batch, or one summary on one chosen cell with the other cell references. Neither choice is approved yet.
- The feature is developer preview. Google describes account verification and Cloud project registration; access for the personal Gmail identity and the connector's OAuth project is not established. Do not assume switching connections enrolls a project. Do not enroll, accept terms or switch to the business account without authorization.
- The connector exposes raw Sheets batchUpdate, but specifically requires a native Sheet ID and prohibits passing an Excel file ID. Its current metadata/comments readers do not expose the preview `commentsViewMode` parameter. A complete integration may require an enrolled custom OAuth/API client, not just a write payload.
- A fresh personal-connector metadata read still reports `application/vnd.ms-excel.sheet.macroenabled.12`. Personal profile identity was verified again. No preview request was sent against the unsupported Excel ID, no file was converted and no comment test was sent.
- Apps Script's regular Range interface is not a separate native-comment solution. Google documents conversion for Office-file Apps Script use; conversion alone does not establish preview access.
- Excel's JavaScript API has native comments, but using it on a downloaded/synchronized workbook would save the file through a different host. It is not a verified Google-editor thread/reply bridge and conflicts with the project's no-replacement policy. Do not implement a ZIP/OOXML patch-and-reupload workaround.

## Decision

There is no verified supported route satisfying all current constraints simultaneously: original XLSM, true Google-editor cell attachment, API-only recurring operations, no source replacement/conversion.

The API path to evaluate would require an explicitly authorized native-Sheet workflow and confirmed preview access first. That is a workflow change, not a permission repair. Test any chosen new route on a separate disposable fixture with fresh permission before touching client comments. Do not make a converted shadow schedule and represent its comments as attached to the original.

The existing editor UI can create a native cell comment (D27 precedent), but recurring browser automation is expressly forbidden and remains disabled. Any narrow exception would require Quentin's explicit change to that rule; daily native-thread reply access would still need verification.

Keep preparing cached clarification drafts and product assets independently. Do not ask for another live test while the technical prerequisites are unresolved.

## Subsequent decision

Quentin accepted the narrow browser exception on 27 September 2026. Use docs/product-clarifications.md for native cell comments and daily reply checks. The API-only route remains unverified; browser authorization does not imply successful comment persistence or a completed human reply roundtrip.
