# Seedance pilot — 27 September 2026

Use **BytePlus ModelArk Seedance 2.0**, model `dreamina-seedance-2-0-260128`, for the pilot. Quentin accepts starting with 2.0 and evaluating 2.5 later. Never upgrade automatically. Dreamina app subscriptions are separate from API access.

## Verified account and cost

Safari inspection confirmed seven unused Seedance 2.0 packs of one million pack tokens each, purchased by Quentin for $30.10 total, expiring 25 December 2026 at 23:59:59 UTC+8. The private account snapshot is in ignored `data/state/byteplus-account.json`. The packs offset 2.0, not 2.5. The activation table still showed 2.0 and 2.5 not activated. The restricted `belle-house-pilot` API key is configured privately and a read-only task-list API check passed. No generation was submitted by the automation.

Published five-second 16:9 examples, without an input video:

| Native output | Seedance 2.0 | Seedance 2.5 |
| --- | ---: | ---: |
| 480p | $0.35 | $0.514 |
| 720p | $0.76 | $1.156 |
| 1080p | $1.87 | $2.843 |

These are benchmarks, not exact quotes for our four-second portrait clips. 2.5 is about 50% more expensive. At 480/720p without video input the rates are $7 versus $10.70 per million tokens; with video input they are $4.30 versus $6.40, but reference-video duration contributes to usage. A lower unit rate does not necessarily mean a cheaper job. Actual usage and each retry must be accounted for.

2.0 pack deductions use a conversion ratio: without video input, 480/720p consumes `7 / 4.3` pack tokens per billed token; 1080p uses `7.7 / 4.3`. Do not equate seven million pack tokens with seven million billed tokens in every mode. 2.5 is marked Generally Available; no evidence of instability was established. Its longer clips and additional editing/reference capabilities are not needed for the initial four-second hero animation.

Official sources: [pricing](https://docs.byteplus.com/en/docs/ModelArk/1544106), [pack rules](https://docs.byteplus.com/en/docs/ModelArk/2191775), [2.5 guide](https://docs.byteplus.com/en/docs/ModelArk/2607688).

## Setup and remaining gates

`scripts/byteplus.py status` reports local setup. `configure-key` accepts an existing key through a hidden terminal prompt and stores it under ignored `data/state/secrets` with owner-only file permissions. Never paste a key into chat, source control or the review website. `check` performs only an authenticated GET to the official task-list endpoint, does not generate, does not follow redirects and redacts provider error bodies. A successful check proves authentication, not model activation or pack coverage.

API base: `https://ark.ap-southeast.bytepluses.com/api/v3`. [API tutorial](https://docs.byteplus.com/api/docs/ModelArk/2298881). [Account keys](https://ai.byteplus.com/ark/region:ap-southeast-1/apikey).

Paid generation remains disabled. Model activation, submission/retrieval and enforceable budget accounting are pending. Credential setup and API authentication are complete. BytePlus automatic billing is enabled: the purchased pack is not a hard account spending cap. The user's $30.10 purchase does not authorize any further charge or increase the recurring $30 ceiling. Track the prepaid cash purchase separately from usage drawdown to avoid counting it twice. Before enabling submissions, reserve pack usage, refresh quota, block uncovered charges, and reconcile each result. Zero automatic paid retries.

For the first motion test use the picked hero as the image reference, 9:16 and four seconds. Start with one 480p preview and consider 720p for the final after review. In 2.0 a preview is a normal billed generation, not the native `draft` mode offered by other versions. Record native and exported resolution separately. Final image/video approval and Drive upload approval remain separate from draft picks.

## Connection verification

Key creation initially failed with `RoleNotExist` for `ServiceRoleForArk`. Quentin explicitly approved the displayed ModelArk cross-service authorization for TOS, VPC and Machine Learning Platform. After authorization, creation succeeded. The key permits only Dreamina-Seedance-2.0; access to all current/future models and custom endpoints is off. The credential is stored with mode 600 under ignored local state, never in Git. An authenticated GET of the video task list succeeded; this did not submit a video, consume generation credits or verify model activation. Sanitized evidence: `data/state/byteplus-connection.json`.
