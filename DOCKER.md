# Run CivicFix with Docker

Docker Compose runs the React/FastAPI app, Prometheus, and Grafana. The app image uses SQLite and contains the application dependencies. Fixture mode runs without model weights. Real mode connects the app to OpenCLIP running natively on a Mac. The resident enters and confirms the description manually in this deployment.

## Start in fixture mode

Install Docker with Compose and run these commands from the repository root on macOS or Linux.

```sh
CIVICFIX_MODE=fixture docker compose up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:8000/api/v1/health/live
```

Open [CivicFix](http://127.0.0.1:8000), [Prometheus targets](http://127.0.0.1:9090/targets), and [Grafana](http://127.0.0.1:3000/d/civicfix-module8/civicfix-module-8). Fixture predictions and votes are simulated and excluded from model and feedback metrics. Stop with `docker compose down` before using the same ports for the real deployment.

## Start real OpenCLIP on macOS with Docker Desktop

Run from the repository root. Install the API and native CLIP environments from the [local setup instructions](README.md#3-system-entry-point). The standard Docker target needs only the CLIP environment on the host. On an existing checkout, refresh the API environment from its lock file.

```sh
.venv-api/bin/python -m pip install -r services/api/requirements.lock
docker info
```

Generate the local token once and start native CLIP in the first terminal.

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

Start the stack in a second terminal.

```sh
docker compose --env-file .runtime/module8/clip.env up -d --build --wait
docker compose --env-file .runtime/module8/clip.env ps
curl -fsS http://127.0.0.1:8000/api/v1/health/live
curl -fsS http://127.0.0.1:8000/api/v1/capabilities
```

- **CivicFix** at [127.0.0.1:8000](http://127.0.0.1:8000). Wait for `classifier.status` to be `ready` in the capabilities response. `description.status` is `unavailable` and aggregate `ready` remains `false` in this deployment. Select **Analyze photo** after uploading a JPEG and confirming a location inside Gainesville. **Original AI suggestions** displays the CLIP category. Enter a factual description and use **Confirm my category and description** before proceeding to review.
- **Prometheus** at [127.0.0.1:9090/targets](http://127.0.0.1:9090/targets). It scrapes `app:8000/metrics` every 15 seconds. Target **UP** confirms scraping. The classifier status is separate.
- **Grafana** at [127.0.0.1:3000/d/civicfix-module8/civicfix-module-8](http://127.0.0.1:3000/d/civicfix-module8/civicfix-module-8). This loopback instance has anonymous Viewer access to the provisioned dashboard. The category panel counts real committed predictions. The processing-time panel shows the cumulative mean CLIP worker duration in seconds.

Compose reaches the host listener at `host.docker.internal:8001` by default. Use the same runtime token for the native service and Compose. The browser uses the app's existing same-origin API and never calls the native listener. To diagnose missing classifier readiness, check the host wrapper logs and verify Docker can reach that address. Keep the listener private.

## Verify and restart

```sh
compose() { docker compose --env-file .runtime/module8/clip.env "$@"; }
compose exec -T app python docker/smoke.py create --clip-only
compose restart app
compose up -d --wait
compose exec -T app python docker/smoke.py verify
compose down
compose up -d --wait
compose exec -T app python docker/smoke.py verify
compose exec -T app python docker/smoke.py delete
```

The smoke uses one real CLIP result and manual report details. Verification checks the same unexpired session, draft, prepared text, and photo. The named `app-data` volume retains SQLite and photos across normal restarts and `down`. Drafts still expire after 24 hours. `down -v` deletes the app data. App metric counters start at zero after an app restart, so keep the app running through both demo batches.

For the labeled fixture browser suite, stop the main stack first to free port 8000. Use an isolated project. These commands build the test image with Chromium and WebKit.

```sh
CIVICFIX_MODE=fixture docker compose -p civicfix-fixture up -d --build --wait app
CIVICFIX_MODE=fixture docker compose -p civicfix-fixture --profile test \
  run --build --rm browser-test npm run e2e -- workflow.spec.ts
docker compose -p civicfix-fixture down
```

Fixture predictions and feedback are excluded from the dashboard. Stop the real stack with `compose down` and stop the native wrapper with Ctrl+C. Use `compose logs -f app` to follow startup, analysis outcomes, and saved feedback types. Logs omit resident report content and feedback comments.

## Review user feedback

The **User feedback** section of the Grafana dashboard shows the last 30 days of
real classification votes, suggested corrections, description votes, and app
ratings. These are voluntary responses. Each rate uses the response count shown
with it. Feedback counts come from SQLite and survive an app restart.

Use the read-only command below to review recent comments from the Docker volume.
For a native app run, use the second command with the same `CIVICFIX_DATA_DIR`
or `CIVICFIX_CONFIG` as the app if you overrode its defaults.

```sh
docker compose exec -T app python scripts/review_feedback.py --days 7 --limit 50
.venv-api/bin/python scripts/review_feedback.py --days 7 --limit 50
```

Comments are printed locally as JSON lines with the UTC submission date and rating.
Feedback stays in the local SQLite database for 30 days and detaches from the
report when the draft is cleared or expires. Grafana displays aggregates.

To exercise feedback in the isolated fixture project described above, run these
commands while that project's app is up. The named volume is used across both
containers. The final step verifies that clearing the draft detaches the saved
feedback.

```sh
docker compose -p civicfix-fixture exec -T app python docker/smoke.py create --fixture --feedback
CIVICFIX_MODE=fixture docker compose -p civicfix-fixture up -d --force-recreate --wait app
docker compose -p civicfix-fixture exec -T app python docker/smoke.py verify
docker compose -p civicfix-fixture exec -T app python docker/smoke.py delete
```

For an isolated real CLIP run, use `create --clip-only --feedback`. The smoke
checks that classification feedback is available while Qwen is unavailable. After
the next Prometheus scrape, Grafana shows the test vote and rating.

## Optional CPU runtime image

The `runtime` Docker target bundles the pinned CPU dependencies for both models.
Its health check waits for both worker processes. For a fixture-only smoke check,
build and start it on a free port 8000.

```sh
docker build --target runtime -t civicfix:cpu .
docker run --rm -d --name civicfix-cpu-fixture -e CIVICFIX_MODE=fixture \
  -p 127.0.0.1:8000:8000 civicfix:cpu
docker ps --filter name=civicfix-cpu-fixture
```

When the container status shows `healthy`, run the smoke check and stop the container.

```sh
docker exec civicfix-cpu-fixture python docker/smoke.py create --fixture
docker stop civicfix-cpu-fixture
```

To try real CPU inference, initialize the pinned weights in a named volume and
mount it into the runtime. This download requires network access and disk space
for the weights.

```sh
docker run --rm -v civicfix-cpu-models:/var/lib/civicfix-models \
  civicfix:cpu python -m services.inference.initialize
docker run --rm --name civicfix-cpu \
  -v civicfix-cpu-models:/var/lib/civicfix-models:ro \
  -v civicfix-cpu-data:/var/lib/civicfix \
  -p 127.0.0.1:8000:8000 civicfix:cpu
```

For real description generation on Apple Silicon, use the [native MLX setup](README.md#3-system-entry-point). The CPU image requires enough memory for both CPU workers and their generation workload.

### Earlier CPU runtime verification

The earlier Linux arm64 run on Docker Desktop passed the production build,
isolated CPU imports, API and frontend tests, browser tests, and draft
persistence across container restarts and recreation. Linux amd64 verification
covered dependency resolution only.

Public weights passed hash verification in a fresh named volume. Both workers
reached readiness offline, and real CLIP classified the pothole photo. The
earlier real CPU Qwen generation failed with an out-of-memory kill when Docker
had 20 GiB on a 24 GB Mac. The supported two-model demonstration uses native
MLX. The [Module 8 write-up](documentation/module-8-deployment.pdf) covers the
standard real Compose deployment with native OpenCLIP.
