# Approved delivery folders

Approved by Quentin on 27 September 2026. Month names also include the year so they remain identifiable if moved. New folders are created for the onboarding week and the following buffered week; legacy folders are untouched. Actual verified folder IDs live in ignored data/state/folder-routes.json.

Keep complete Monday–Sunday weeks under the calendar year/month of their Monday. Never split or duplicate a crossing week.

```text
Delivery root/
  2026/
    09 - September 2026/
      28-09-2026 to 04-10-2026/
        Monday 28-09-2026/
        Tuesday 29-09-2026/
        ...
        Sunday 04-10-2026/
    12 - December 2026/
      28-12-2026 to 03-01-2027/
        Friday 01-01-2027/
```

Day-first dates use hyphens because slashes create accidental hierarchy in local files. Every day is self-contained: weekday, day, month, year. A January day can legitimately be inside a December-owned week. The dates, not the parent month label, determine its posting date.

This is a filing convention, not a report of monthly activity. Monthly reporting filters actual posting dates from the local queue, not parent folders. Within year/month, week names begin with the day and sort chronologically. Day folders can be ordered by their date metadata/manifest; alphabetic weekday order is not chronological. Add 01–07 prefixes only if Drive ordering becomes a real problem.

At three posts per day, keep approved deliverables directly in each day, with explicit slot/product/format/sequence in filenames. Avoid extra format folders initially. Drafts and source files remain local, preventing accidental use of unfinished files.

Filename example: `28-09-2026_morning_dior-bois-dargent_feed_01_v01.png`. On review, show the exact proposed destination and filenames. Keep legacy folders untouched. Create only active/planned weeks' hierarchies, save actual folder IDs, and reuse by parent ID + exact name. Never infer a Drive path from names alone or create duplicates on retry.
