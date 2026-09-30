
## Boost allocation and explicit features — 28 September 2026
Read every actual Boost flag before daily allocation. The former permanent Monday Bois pilot pin is superseded. A saved lower-priority choice must expose a replanning requirement rather than silently assigning a boosted perfume a still. Record current source-bound reasons for every deferred boost; unresolved allocation blocks completion/release. Prioritize verified store campaign priorities and Boost; user-reported bestseller is distinct from audited sales. Choose a genuine multibeat 10–30s feature when explicitly requested and budgeted. Current Sauvage Eau Forte request permits one additional Monday feature while retaining the delivered Bois pilot; other dates keep the normal one-per-day ceiling. Portrait 720p minimum, sound, exact-product references, native crops, scripted monochrome ending, no automatic retries. Twelve generated seconds use a $3 reservation inside $20 planned/$10 protected buffer; the reservation is not the actual bill.

# Story selection and cadence

Current policy, 27 September 2026: at most **one perfume per posting day** receives video, across all posting slots. Zero is allowed. Features consume the same daily slot; any short cutdown uses that perfume's existing footage. This supersedes every-perfume video and older landscape/silent guidance.

Every perfume still receives the three-image set plus a reviewed 9:16 story. Most stories can be still adaptations of the context hero. Choose `story_plan.format: still` with an image asset role `story`, or `short` / `feature` with asset role `video`. Without an explicit plan, an existing motion brief preserves its format; otherwise new jobs default to still. Never silently convert existing video assets into stills or transfer their approval.

## Choosing the daily perfume

1. Prioritize an explicit verified campaign/store priority, then the actual schedule Boost? flag. Likes, prestige and a high price do not establish best-seller status.
2. Require a useful motion idea and exact bottle/scent source readiness. Otherwise retain a still story, even on a boosted day.
3. Check the full estimated request cost and existing monthly commitments against the remaining $20 planned allowance. Protect $10; never fill days simply to reach a quota.
4. Persist the chosen job, posting date, source/brief revision, format, rationale and estimate locally. Reuse the saved choice on reruns. Source/date changes or insufficient budget require explicit replanning, not a silent swap.

`scripts/planning.py select_daily_videos` is a pure selection helper with stable saved choices and budget/daily checks. It does not submit requests or run unattended. Intake supplies source-backed priority/readiness and current full-request estimates; persist its result in each local review manifest as `story_plan`. A proposal is not spending authorization. Account reservation and delivery workers remain separate and HD/audio submission is still unavailable.

The current Bois d’Argent pilot retains Monday 28 September's video slot to finish the work already started. No extra Monday perfume video by default. Other cached boosted candidates remain candidates, not generation orders. Recheck live schedule before production; no monthly demand has been verified.

## Formats and budget

- Short: target 4 seconds, strictly below 5, meaningful motion with readable product payoff.
- Feature: 10–30 seconds inclusive; start with one 12-second film/month. A second requires verified business/creative purpose and budget. It replaces a short slot rather than adding another perfume that day.
- Video generation: 9:16 portrait, minimum 720p, sound requested and listened to in QA. No paid 480p drafts, automatic retries, inset/padding or video upscaling. Follow docs/video-framing.md and docs/video-review-method.md.
- Still story: derive from the hero only when native quality, bottle and composition survive. Recompose logo after cropping; review the actual story file. No automatic blurry backdrop or unreviewed reuse of the feed approval.

The private cost planner now illustrates 20 shorts + one 12s feature on 21 separate days: $17.388 with a 25% extra-attempt forecast allowance. In a hypothetical 93-post month, the other 72 stories are stills. Actual rate/request/coverage verification and any existing usage may reduce capacity. See docs/video-cost-planner.md.

The dashboard validates the selected story's type/ratio/duration, audio presence for video and the daily cap before final approval. It does not itself certify artistic quality, audible sound, spending permission or Drive delivery.
