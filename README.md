# CivicFix

## 1. Project title and overview

CivicFix helps Gainesville, Florida residents prepare nonemergency infrastructure
reports from a photo. It suggests an issue category and a factual description,
matches a confirmed location to a reporting destination when possible, and
exports a resident-reviewed report as PDF or plain text. Residents submit
through the destination’s official channel.

CivicFix supports potholes, damaged streetlights, damaged signs, leaking
hydrants, and suspected illegal dumping. Developed for EGN 6216 AI Systems,
Fall 2026.

### Evaluation results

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
[Final report](documentation/final-report.pdf)

## 2. Repository contents

| Path | Purpose |
| --- | --- |
| `apps/web/` | React frontend and browser tests |
| `services/api/` | FastAPI entry point, routing, SQLite, reports, and feedback |
| `services/inference/` | Local model workers, validation, and classification policy |
| `data/`, `routing/` | Shareable sample photos, attribution, and geographic source data |
| `experiments/`, `evaluation/`, `scripts/` | Model experiments, evaluation, local launcher, and utilities |
| [`Dockerfile`](Dockerfile), [`compose.yaml`](compose.yaml), `docker/` | Container builds, Compose services, smoke checks, and monitoring configuration |
| `contracts/`, `config/` | OpenAPI contract and example configuration |
| [`documentation/`](documentation/README.md) | Proposal, completed project template, and semester reports |
| [`videos/`](videos/README.md) | Screencast link and photo credit |

The app groups source by frontend and backend service. Deployment files are
at the root for Docker Compose. The Prometheus configuration and Grafana
dashboard live under `docker/`.

### Architecture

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

## 3. System entry point

The main entry point is [`scripts/civicfix.py`](scripts/civicfix.py), which
starts [`services/api/civicfix/main.py`](services/api/civicfix/main.py) and, in
development mode, the Vite server.

### Run locally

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

### Run with Docker Compose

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

For a real classifier with the containerized app, follow [section 5](#5-deployment-strategy).

### Verify the installation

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
model workers. [Run the real-model checks](documentation/README.md#real-model-browser-checks)

Submission verification on December 8, 2026 passed 101 API and inference tests,
10 frontend unit tests, 12 fixture browser tests across Chromium and WebKit, and
5 real-model Chromium scenarios on Apple Silicon. The standard Compose stack
served the app and both monitoring services. Real OpenCLIP runs moved the
prediction, duration, and feedback metrics. Those metrics exclude fixture runs.

## 4. Video demonstration

[Watch or download the narrated CivicFix demo (MP4)](https://github.com/Itz-Viggy/civicfix/releases/download/egn6216-final/CivicFix-System-Demo.mp4)

The screencast starts the app from a terminal, runs a sample pothole report
with both real models, downloads a reviewed PDF, and shows the API logs and
Prometheus/Grafana updating. It finishes by uploading a blurred photo and
showing how the resident can replace it. The sample report stays local.
[Video and attribution notes](videos/README.md)

## 5. Deployment strategy

The standard stack builds the React/Vite client into a FastAPI image and runs
it with Prometheus and Grafana. The image runs as a non-root user. Compose
binds the three exposed ports to loopback and keeps the database and photos in
a named volume. In real mode, FastAPI calls OpenCLIP on the Mac host through a
private token-protected bridge. The Docker workflow keeps descriptions manual.
The native Apple Silicon workflow runs both OpenCLIP and Qwen.

For real Docker deployment, install the API and OpenCLIP environments in
[section 3](#3-system-entry-point) and stop any app using port 8000. Run the
following from the repository root in the first terminal.

```sh
mkdir -p .runtime/module8
if [ ! -s .runtime/module8/clip.env ]; then
  (umask 077; printf 'CIVICFIX_CLIP_TOKEN=%s\n' "$(openssl rand -hex 32)" > .runtime/module8/clip.env)
fi
set -a
. ./.runtime/module8/clip.env
set +a
CIVICFIX_CLASSIFIER_TIMEOUT=60 .venv-api/bin/python -m uvicorn \
  services.inference.host_clip:app --host 127.0.0.1 --port 8001 --workers 1 --no-access-log
```

Start and check Compose in a second terminal.

```sh
docker compose --env-file .runtime/module8/clip.env up -d --build --wait
docker compose --env-file .runtime/module8/clip.env ps
curl -fsS http://127.0.0.1:8000/api/v1/capabilities
```

Wait for `classifier.status` to report `ready`. The same capabilities response
reports `description.status` as `unavailable` in this deployment. Open
[CivicFix](http://127.0.0.1:8000), analyze a sample photo, and enter and confirm
the description before reviewing the report. Stop Compose with
`docker compose --env-file .runtime/module8/clip.env down` and stop the host
worker with <kbd>Ctrl</kbd>+<kbd>C</kbd>. [Dockerfile](Dockerfile) ·
[Container verification and CPU limits](DOCKER.md)

## 6. Monitoring and metrics

Start the Compose monitoring services with the commands in [section 3](#3-system-entry-point). Prometheus scrapes [`/metrics`](http://127.0.0.1:8000/metrics) every 15 seconds.
[`/api/v1/health/live`](http://127.0.0.1:8000/api/v1/health/live) checks HTTP
liveness, and [`/api/v1/capabilities`](http://127.0.0.1:8000/api/v1/capabilities)
reports model readiness. **UP** in Prometheus confirms the scrape succeeded.

| Metric | What it tells you and when to act |
| --- | --- |
| `civicfix_classification_predictions_total` | Counts committed real supported predictions by category. Shows usage and category mix. If a confirmed real prediction leaves the count unchanged, check the scrape target, worker readiness, and backend outcome. |
| `civicfix_classification_duration_seconds` | Measures OpenCLIP worker time for supported and rejected results. The Grafana panel shows cumulative mean worker time, excluding Qwen and HTTP time. Investigate a sustained rise under a comparable workload or repeated timeouts. |
| `civicfix_feedback_classification_votes`, `civicfix_feedback_classification_corrections` | Shows voluntary category votes and suggested corrections. Repeated corrections for the same class warrant a review of prompts and representative validation images. |
| `civicfix_feedback_description_votes` | Shows helpful or inaccurate votes for generated descriptions. Repeated inaccurate votes warrant checking generated claims against labeled images before changing the prompt. |
| `civicfix_feedback_experience_ratings` | Shows the voluntary 1–5 experience rating distribution. A recurring low-rating pattern warrants reviewing opt-in comments and reproducing the affected workflow. |

These checks guide manual investigation. The local stack has no automated alerts. Fixture traffic is excluded. Inference counters reset when the app restarts.
Feedback aggregates cover the latest 30 days and survive restarts in SQLite.
Voluntary votes come from users who choose to respond and cannot establish
model accuracy. Residents can also leave an optional comment. Comments stay
in SQLite and are absent from metrics and routine logs. The backend records
analysis outcomes and saved feedback types on standard output. Read recent
comments locally with [the feedback review command](DOCKER.md#review-user-feedback).

## 7. Project documentation

- [Completed AI System Project template, Milestones 5 and 6](documentation/ai-system-project-template.docx)
- [Revised project proposal](documentation/project-proposal.pdf)
- [Final project report](documentation/final-report.pdf)
- [Earlier milestones and Module 8 deployment evidence](documentation/README.md)
- [Docker and monitoring guide](DOCKER.md)
- [OpenAPI contract](contracts/openapi.json)
- [Routing source records](routing/sources.json)

## 8. Version control practices

The semester history uses descriptive commits and separate branches for
dataset preparation, application foundations, model experiments, and the
reporting workflow. Pull requests on GitHub record the integration of the
dataset, application foundation, and model experiments.

The submission changes were reviewed against the app's entry points and the
current OpenAPI schema, then checked in an isolated checkout with fresh
dependency installations. API, browser, Docker, and secret checks ran before
publication. The repository's course work is attributed to Vignesh Sundararajan.
AI assistants helped implement and review changes, curate dataset labels,
review experimental descriptions, and prepare the submission. The demo
narration uses a synthesized voice. [Commit history](https://github.com/Itz-Viggy/civicfix/commits/main/)

## 9. If not applicable

- Separate `src/`, `deployment/`, and `monitoring/` folders would duplicate the
  existing service and Docker structure. Section 2 identifies the equivalent
  paths. Kubernetes, a hosted production service, and an automatic deployment
  pipeline were unnecessary for the local single-machine deployment.
- The project uses pretrained models and downloads verified public weights
  during setup. Including those binaries would make ordinary clones much
  larger. The repository includes the small licensed development collection
  and its attribution records.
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
  when tiles or browser location are unavailable. Runtime databases stay out
  of Git.
- The source repository has no separate application license. Each bundled
  photo is distributed under the license or public-domain status in the
  [photo manifest](data/labels.csv). See the
  [routing source records](routing/sources.json) for geographic data.
