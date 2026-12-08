# CivicFix

## 1. Project overview

CivicFix helps Gainesville, Florida residents prepare nonemergency infrastructure
reports from a photo. It suggests an issue category and a factual description,
matches a confirmed location to a reporting destination when possible, and
exports a resident-reviewed report as PDF or plain text. Residents submit
through the destination’s official channel.

CivicFix supports potholes, damaged streetlights, damaged signs, leaking
hydrants, and suspected illegal dumping. Developed for EGN 6216 AI Systems,
Fall 2026.

## 2. System architecture

```mermaid
flowchart LR
    Resident --> Web["React / Vite"]
    Web --> API["FastAPI"]
    API --> Local["SQLite and sanitized photos"]
    API --> Routing["Gainesville boundary and road inventory"]
    API --> CLIP["OpenCLIP ViT-B/32"]
    CLIP -->|"Supported photo"| Qwen["Qwen3-VL-4B-Instruct"]
    API --> Metrics["Prometheus"]
    Metrics --> Grafana
    Web --> Export["Reviewed PDF or text"]
```

The API validates the upload, removes photo metadata, and stores a local
draft. Both native model workers receive the sanitized image. OpenCLIP can
request a sharper photo or reject unsupported content before Qwen runs. The
location and resident observations stay out of the model inputs. Routing uses
the confirmed location, issue category, and bundled road-maintainer data.
Residents review the suggestions, resolve uncertain details, and confirm the
report before exporting.

| Path | Contents |
| --- | --- |
| `apps/web/` | React client and browser tests |
| `services/api/` | FastAPI, routing, local storage, exports, and feedback |
| `services/inference/` | Model workers, validation, and classification policy |
| `data/`, `routing/` | Curated photos, attribution, and geographic source data |
| `experiments/`, `evaluation/` | Reproducible model experiments and integration checks |
| `docker/`, `compose.yaml` | Containers, smoke checks, Prometheus, and Grafana |
| `contracts/`, `docs/` | API schema and semester documentation |

## 3. Data and evaluation

The dataset contains 43 Wikimedia Commons photographs. Four categories have
10 images each and leaking hydrants have three. The manifest records the
source, license, author, transformations, and checksum for each image.
[Photo manifest](data/labels.csv) · [Dataset notebook](playground.ipynb)

| Evaluation | Development images | Measured results |
| --- | ---: | --- |
| CLIP initial category prompts | 43 | 40/43 correct (93.02%), macro-F1 0.9101 |
| CLIP revised category prompts | 43 | 41/43 correct (95.35%), macro-F1 0.9304 |
| November app classification with rejection policy | 43 | 42/43 correct (97.67%), macro-F1 0.9505, four close alternatives flagged, 45.82 ms mean worker time |
| Qwen baseline prompt | 20 | 16 valid outputs, 8/16 with no unsupported claims in agent review, mean generation 8.15 s |
| Qwen self-check prompt revision | 20 | 15 valid outputs, 7/15 with no unsupported claims in agent review, mean generation 7.87 s |

The two offline CLIP runs forced a category choice. The November app policy
answered all 43 development photos and rejected an unrelated portrait and a
blurred image in separate browser checks. This sample cannot establish
classifier reliability on resident uploads. [Offline CLIP results](experiments/first_model_exploration/results.json) ·
[November classification records](evaluation/november-classification.json)

The Qwen factuality review was performed by an agent on development images.
The self-check prompt produced fewer valid and supported drafts. The final
description prompt passed targeted integration checks and still needs a
comparable factuality evaluation. [Qwen findings](experiments/description_evaluation/FINDINGS.md) ·
[Experiment notebook](experiments/first_model_exploration/training_experiments.ipynb) ·
[Final report](docs/course/final-report.pdf)

## 4. Local setup

Use Python 3.12 and the Node version in [`.nvmrc`](.nvmrc). From a terminal on
macOS or Linux, clone the repository and install the locked dependencies.

```sh
git clone https://github.com/Itz-Viggy/civicfix.git
cd civicfix
python3.12 -m venv .venv-api
.venv-api/bin/python -m pip install -r services/api/requirements.lock
npm --prefix apps/web ci
.venv-api/bin/python scripts/civicfix.py dev --fixture
```

Open [CivicFix on port 5173](http://127.0.0.1:5173). Fixture mode labels
simulated suggestions in the UI and requires no model downloads. Press
<kbd>Ctrl</kbd>+<kbd>C</kbd> to stop the frontend and API.

To run both real models natively, use Apple Silicon macOS. The local model
setup and demo use a Mac with 24 GB of memory. Install both model environments
once from the repository root. Setup downloads and verifies the pinned weights.

```sh
python3.12 -m venv .venv-inference/clip
.venv-inference/clip/bin/python -m pip install \
  -r experiments/first_model_exploration/requirements-macos.lock
.venv-inference/clip/bin/python -m experiments.first_model_exploration.setup_model

python3.12 -m venv .venv-inference/qwen
.venv-inference/qwen/bin/python -m pip install \
  -r experiments/description_evaluation/requirements-qwen-macos.lock
HF_HUB_DISABLE_XET=1 .venv-inference/qwen/bin/python \
  -m experiments.description_evaluation.setup_model

npm --prefix apps/web run build
.venv-api/bin/python scripts/civicfix.py start
```

Open [CivicFix on port 8000](http://127.0.0.1:8000). Wait until the classifier
and description worker both show **Ready** at the analysis step. The same app
can run with hot reload using `dev`. To serve the built frontend with fixture
inference, use `start --fixture`.

### Configuration

Set overrides in the server environment. For custom local settings, copy
[`config/app.example.toml`](config/app.example.toml) and set `CIVICFIX_CONFIG`
to its path.

| Variable | Purpose and default |
| --- | --- |
| `CIVICFIX_MODE` | `real` or `fixture`. The local launcher selects the mode with `--fixture`. Compose reads it from the shell or environment file. |
| `CIVICFIX_DATA_DIR` | Local database and photo directory. Defaults to `.runtime/app` natively and `/var/lib/civicfix` in the container. Use a separate directory for demos. |
| `CIVICFIX_MODEL_DIR` | Model cache. Defaults to `.runtime/models`. The optional CPU image uses `/var/lib/civicfix-models`. |
| `CIVICFIX_CLIP_PYTHON`, `CIVICFIX_QWEN_PYTHON` | Override the separate worker interpreters under `.venv-inference/`. |
| `CIVICFIX_QWEN_BACKEND` | `mlx` natively. The optional CPU Docker target uses `transformers`. |
| `CIVICFIX_CLIP_URL`, `CIVICFIX_CLIP_TOKEN` | Address and private shared token for the native OpenCLIP service used by Compose. See [`.env.example`](.env.example). |
| `CIVICFIX_ANALYSIS_TIMEOUT` | Overall deadline. Defaults to 60 seconds locally and 75 seconds in Compose. |
| `CIVICFIX_MODEL_LOAD_TIMEOUT`, `CIVICFIX_CLASSIFIER_TIMEOUT`, `CIVICFIX_DESCRIPTION_TIMEOUT` | Worker startup, classification, and description deadlines. Native defaults are 120, 10, and 45 seconds. |

## 5. Docker deployment

Install Docker with the Compose plugin. Start the app, Prometheus, and Grafana
in fixture mode from the repository root on macOS or Linux.

```sh
CIVICFIX_MODE=fixture docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health/live
```

Open [CivicFix](http://127.0.0.1:8000),
[Prometheus targets](http://127.0.0.1:9090/targets), and
[the Grafana dashboard](http://127.0.0.1:3000/d/civicfix-module8/civicfix-module-8).
All three services bind to loopback. Stop them with `docker compose down`.
The named volume retains draft and feedback data through ordinary restarts.

The standard real Compose deployment uses a token-protected OpenCLIP worker on
the Mac host. Enter and confirm the description manually in that deployment.
Use native macOS for the full real two-model flow. The
[Docker guide](DOCKER.md) includes host setup, fixture and real smoke checks,
and the limits of the optional CPU image.

## 6. Monitoring and user feedback

Prometheus scrapes [`/metrics`](http://127.0.0.1:8000/metrics) every 15 seconds.
[`/api/v1/health/live`](http://127.0.0.1:8000/api/v1/health/live) checks HTTP
liveness, and [`/api/v1/capabilities`](http://127.0.0.1:8000/api/v1/capabilities)
reports model readiness. **UP** in Prometheus confirms the scrape succeeded.

| Metric | Why it is tracked |
| --- | --- |
| `civicfix_classification_predictions_total` | Counts committed real supported predictions by category. Shows usage and category mix. |
| `civicfix_classification_duration_seconds` | Measures OpenCLIP worker time for supported and rejected results. Helps diagnose inference slowdowns. The Grafana panel shows the cumulative mean, excluding Qwen and HTTP time. |
| `civicfix_feedback_classification_votes`, `civicfix_feedback_classification_corrections` | Shows voluntary category votes and suggested corrections. Helps identify classes to review. |
| `civicfix_feedback_description_votes` | Shows helpful or inaccurate votes for generated descriptions. Helps identify descriptions worth reviewing. |
| `civicfix_feedback_experience_ratings` | Shows the voluntary 1–5 experience rating distribution. Helps track perceived usability. |

Fixture traffic is excluded. Inference counters reset when the app restarts.
Feedback aggregates cover the latest 30 days and survive restarts in SQLite.
Voluntary votes come from users who choose to respond and cannot establish
model accuracy. Residents can also leave an optional comment. Comments stay
in SQLite and are absent from metrics and routine logs. The backend records
analysis outcomes and saved feedback types on standard output. Read recent
comments locally with [the feedback review command](DOCKER.md#review-user-feedback).

## 7. Verification and demo

Run the API and inference tests, frontend contract checks, unit tests, and
browser tests from a development checkout. Stop any running app first to free
ports 8000 and 5173.

```sh
.venv-api/bin/python scripts/civicfix.py test
npm --prefix apps/web run check:contracts
npm --prefix apps/web run typecheck
npm --prefix apps/web test
npm --prefix apps/web run build
(cd apps/web && npx playwright install chromium webkit && npm run e2e -- workflow.spec.ts)
```

The [Docker smoke checks](DOCKER.md#verify-and-restart) verify report
preparation and persistence across restarts. The opt-in real browser suite
checks report export, routing clarification, and photo rejection with actual
model workers. [Run the real-model checks](docs/README.md#real-model-browser-checks)

Submission verification on December 8, 2026 passed 101 API and inference tests,
10 frontend unit tests, 12 fixture browser tests across Chromium and WebKit, and
5 real-model Chromium scenarios on Apple Silicon. The standard Compose stack
served the app and both monitoring services. Real OpenCLIP runs moved the
prediction, duration, and feedback metrics. Those metrics exclude fixture runs.

The walkthrough covers startup, an illustrative pothole report, model
suggestions, feedback, live metrics, and recovery from an unclear photo. It
uses a [CC BY-SA 4.0 photo by Thomas Booker](https://commons.wikimedia.org/wiki/File:A_photo_of_a_pothole_2021-07-11.jpg)
and a sample Gainesville location. Video link pending publication.

## 8. Project documentation

- [Revised project proposal](docs/course/project-proposal.pdf)
- [Semester documentation and reproducible evidence](docs/README.md)
- [Final project report](docs/course/final-report.pdf)
- [Docker and monitoring guide](DOCKER.md)
- [OpenAPI contract](contracts/openapi.json)
- [Routing source records](routing/sources.json)

## 9. Limitations and justified omissions

- CivicFix supports Gainesville nonemergency reports. A pin off the road,
  conflicting maintenance records, or unclear ownership can require a more
  precise location or manual review. Model suggestions cannot establish facts
  such as electrical status, ownership, or whether dumping is illegal.
- Duplicate detection was deferred because the project lacks a representative
  history of municipal reports. CivicFix leaves portal authentication, form
  entry, attachments, and submission to the resident because agency workflows
  differ. The app has no municipal integration credentials.
- Photos and drafts expire after 24 hours. Feedback expires after 30 days
  and detaches from the report when the draft expires or is cleared. Cleanup
  runs while the app is on or the next time it starts.
- Map tiles need network access. Residents can enter coordinates manually
  when tiles or browser location are unavailable. Native model setup also
  needs network access to download weights once. Model binaries and runtime
  databases are kept out of Git.
- The source repository has no separate application license. Each bundled
  photo is distributed under the license or public-domain status in the
  [photo manifest](data/labels.csv). See the
  [routing source records](routing/sources.json) for geographic data.
