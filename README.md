# Belle House creative studio

Local review website, read-only schedule intake, image/video production following the organization workflow and [production briefs](agents/README.md), automatic short-video generation within budget, and a background Google Drive delivery worker. Current rules live in [AGENTS.md](AGENTS.md) (see its "Current values at a glance" table).

- **Delivery:** a LaunchAgent runs `scripts/desktop_delivery.py tick` every minute and releases accepted, QA-passed files into the signed-in Google Drive desktop mount. See [desktop delivery](docs/desktop-delivery.md).
- **Acceptance:** complete sets are accepted automatically after exact-file QA; a comment or rejection holds them.
- **Paid generation:** the day's selected 4–7 s short generates automatically (one per posting day, ≤ $1.75 reserved each); 12 s features need an attended authorization. All within a $30/month cap ($20 planned + $10 protected buffer), with no automatic retries. See [video provider](docs/video-provider.md).

## Safety switches (`config/workflow.json`)

| Switch | Effect when `false` |
|---|---|
| `automatic_upload_enabled` | Master switch: no file is written to Drive (checked before every write, including libraries) |
| `desktop_delivery.enabled` | The delivery worker does nothing |
| `paid_generation_enabled` | Master switch: no paid generation request is submitted |
| `video_automation.enabled` | The day's selected short no longer generates automatically (features always need attended authorization) |
| `pilot_video_authorization.enabled` | The exact one-shot request is not authorized |

The dashboard's Production status panel shows the switches and any active delivery-timing exceptions.

## Setup

Use the project virtual environment for the dashboard, tests and scripts.

```sh
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/dashboard.py serve --port 8767        # http://127.0.0.1:8767/
.venv/bin/python -m unittest discover -s tests                 # test suite (unittest, no pytest)
```

**Delivery worker runtime.** The LaunchAgent runs the project `.venv` Python (switched 1 October 2026, after granting `Python.app` Google Drive access in System Settings › Privacy & Security). macOS grants Drive access per program: if the venv is rebuilt from a different Python, grant that one access too. Reinstall with `.venv/bin/python scripts/desktop_delivery.py install`. The installer proves Drive access with a one-shot launchd probe (identities, folder listing, workbook read) and only then swaps the worker under the delivery lock; otherwise the current worker is left untouched.

`ffprobe`/`ffmpeg` (Homebrew) validate and compose video. The python.org build lacks the macOS keychain roots, so `byteplus.py` and `seedance.py` verify certificates through `truststore` (installed from requirements). Never disable certificate verification. On 1 Oct 2026 a submit from an environment without it failed the TLS handshake (`URLError`); the task list showed no request was sent, and the ledger row was reconciled to `not_submitted` (see `data/state/video-reconciliations.json`).

## Workflow

The website saves picks, passes and optional comments on actual drafts in a local SQLite database. Creative direction is inferred from project-local review history, separately for images and video. See [dashboard documentation](docs/dashboard.md).

Start with [active generation inputs](docs/generation-inputs.md). Read [workflow](docs/workflow.md), [sources](docs/product-sources.md) and [export sizes](docs/export-specs.md). Project-only image and video memory lives in `memory/`. Raw workbook, local evidence, review database, generated assets and `tmp/` scratch scripts stay out of git. Automatic spreadsheet comments and reply polling are cancelled.

The private personal repository is https://github.com/QuentinLCS/belle-house. Legacy Drive folders and the source workbook remain unchanged.
