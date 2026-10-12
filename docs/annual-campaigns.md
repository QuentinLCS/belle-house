# Annual campaign planning — 4 October 2026

The six selected events apply to new perfume and handbag planning alike. Resolve against the **posting date in Asia/Ho_Chi_Minh**, not the generation date. Use one active event; do not blend consecutive campaigns or introduce extra events or unapproved colors.

| Event | Inclusive campaign window |
|---|---|
| Tết | 14 days ending on verified Vietnamese Tết day 1 |
| International Women’s Day | 14 days ending March 8 |
| Vietnam National Day | August 20–September 2 |
| Vietnamese Women’s Day | October 7–20 |
| Halloween | October 21–31 (11 days) |
| Christmas | December 12–25 |

Build a new day-plan payload with `planning.build_new_day_plan(posting_date, jobs, as_of=local_today, existing_plan=saved_plan_or_none, existing_job_ids=ids_with_prior_briefs_or_assets, video_job=chosen_job, video_reason=reason)`. This callable adds campaign metadata to genuinely new entries, returns a deep copy of an existing plan without changes, and leaves existing job entries untouched. The orchestrator supplies persisted-state evidence and writes the resulting payload through `state_patch.py`; the builder itself writes nothing.

For individual new entries, the builder calls `planning.new_plan_campaign(posting_date, as_of=local_today, product_type=resolved_type, already_planned=has_existing_plan_or_brief_or_assets)`. Persist the returned `annual_campaign` only for `status: new_plan`, through the orchestrator’s normal state patch. Pass it to the art director with the day-plan entry. Existing plans, briefs and assets—including category-less historical records—return `preserved_existing` with no changes; do not retrofit missing campaign fields. The helper trusts the caller’s `already_planned` flag and does not inspect storage: the orchestrator must check existing job evidence before invoking it. Past posting dates also return no changes. This is an explicit orchestrator planning step, not an autonomous theme generator or delivery override.

Read-only preview: `python3 scripts/annual_campaigns.py 2026-10-21 --as-of 2026-10-04 --product-type perfume`. Use `--already-planned` to preview preservation. The CLI writes nothing. Unknown categories require intake resolution first.

Verified Tết day 1 dates are February 17, 2026 and February 6, 2027, yielding February 4–17 and January 24–February 6 windows. Other years keep Tết explicitly in `unresolved_events`, even when a fixed event resolves. Research that year’s Vietnamese date before assigning its Tết window; do not infer from another year or another country’s lunar calendar. Fourteen inclusive days means subtracting 13 days, so March’s window starts February 23 in ordinary years and February 24 in leap years.

Date evidence: [Vietnam Government News, Tết 2026](https://baochinhphu.vn/ron-rang-don-xuan-binh-ngo-2026-khap-chau-a-102260217080045416.htm), [Vietnam calendar 2027](https://www.timeanddate.com/holidays/vietnam/2027), [UN Women’s Day](https://www.un.org/en/observances/womens-day/background), [Vietnam Tourism National Day](https://vietnam.travel/vi/things-to-do/festival-event/80th-anniversary-national-day-vietnam), and [Vietnam Women’s Union](https://vwu.vn/tin-chi-tiet/-/chi-tiet/vietnamese-women-brighten-landscape-of-vietnam-13252-602.html). Sources establish event dates, not campaign-window choices, statutory leave or store promotions. The windows are user policy. Research receipts remain under `~/.codex/task-evidence/belle-house-annual-calendar-research-r1/`.

Campaign art preserves exact product identity, authentic retail packaging and one coherent palette across all four photographs. The fourth perfume photo shows the bottle outside and beside its fully closed recognizable exact retail box. Themes do not authorize invented packaging colors, factual details, ownership, offers or fragrance notes. Existing independent QA, substantive studio diversity, budget and desktop delivery requirements remain. No historical prompt, master, approval or delivery fingerprint is changed by calendar resolution.
