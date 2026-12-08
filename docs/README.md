# CivicFix project documentation

These are the original semester artifacts for EGN 6216 AI Systems, Fall 2026.
They reflect the project at the time each was written. For current behavior
and commands, use the [repository README](../README.md) and the [Docker guide](../DOCKER.md).

| Stage | Original artifact |
| --- | --- |
| Proposal | [Revised project proposal](course/project-proposal.pdf) |
| System design | [Milestone 2](course/milestone-2-system-design.docx) |
| Data pipeline and management | [Milestone 3](course/milestone-3-data-pipeline.docx) |
| AI component and experimentation | [Milestone 4](course/milestone-4-ai-experimentation.docx) |
| Integration and operational readiness | [Milestones 5 and 6](course/milestones-5-and-6-integration.docx) |
| Containerized deployment and monitoring | [Module 8 deployment evidence](course/module-8-deployment.pdf) |
| Final synthesis | [Final report](course/final-report.pdf) |

The proposal considered Next.js, PostGIS and automated form filling. CivicFix
ships a React/Vite frontend, a local SQLite database, bundled routing data,
and a resident-reviewed export. The historical milestone documents retain
their original repository links, design proposals and measurements.

## Reproducible evidence

- The [dataset notebook](../playground.ipynb) and [photo manifest](../data/labels.csv)
  describe the 43-image collection, including author, source, licensing and
  transformation records for each image. The [source records](../data/source_records.json)
  preserve the original file metadata and license evidence.
- The [combined model notebook](../experiments/first_model_exploration/training_experiments.ipynb),
  [CLIP results](../experiments/first_model_exploration/results.json), and
  [Qwen findings](../experiments/description_evaluation/FINDINGS.md) contain
  evaluation outputs and experiment context.
- The [OpenAPI schema](../contracts/openapi.json) is the machine-readable API
  contract. The [routing source records](../routing/sources.json) identify
  the geographical inputs and their limits.

## Real-model browser checks

Set up the native model environments using the [local setup instructions](../README.md#4-local-setup).
Prepare the two negative-test images from the repository root.

```sh
mkdir -p .runtime/goal-photo-verification
curl -fL https://raw.githubusercontent.com/scikit-image/scikit-image/v0.25.2/skimage/data/astronaut.png \
  -o .runtime/goal-photo-verification/astronaut.png
.venv-api/bin/python - <<'PY'
from PIL import Image, ImageFilter

with Image.open('data/images/commons-0a68e3b438.jpg') as photo:
    photo.convert('RGB').filter(ImageFilter.GaussianBlur(32)).save(
        '.runtime/goal-photo-verification/blurred-pavement.jpg', quality=90)
PY
```

Start the built app in one terminal and run the Chromium suite in another.

```sh
npm --prefix apps/web run build
CIVICFIX_DATA_DIR=.runtime/real-e2e-app .venv-api/bin/python scripts/civicfix.py start
```

```sh
(cd apps/web && npx playwright install chromium)
CIVICFIX_E2E_REAL=1 CIVICFIX_E2E_BASE_URL=http://127.0.0.1:8000 \
  npm --prefix apps/web run e2e -- real.spec.ts --project=chromium
```

The suite verifies that a clear pothole reaches local export and that an unrelated
portrait and an unclear photo stop at real classification. Test reports stay
local. The [NASA astronaut portrait](https://scikit-image.org/docs/stable/api/skimage.data.html#skimage.data.astronaut)
is public domain. The [pothole photograph by Thomas Booker](https://commons.wikimedia.org/wiki/File:A_photo_of_a_pothole_2021-07-11.jpg)
and its blurred derivative are CC BY-SA 4.0.
