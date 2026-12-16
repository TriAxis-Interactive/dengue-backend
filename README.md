# dengue-backend

API and orchestration hub for the **Dengue Early-Warning** system (Sri Lanka).

This FastAPI service sits between citizens, health authorities, object storage, and ML. It accepts citizen reports, mediates photo access for CNN jobs, ingests forecast and CNN batches from `dengue-ml`, and serves public reads to `dengue-web` / `dengue-mobile`.

**It does not train models.** Training and batch inference live in [`dengue-ml`](https://github.com/TriAxis-Interactive/dengue-ml). API shapes are pinned to [`dengue-shared` `v0.1.0`](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/tree/v0.1.0).

---

## At a glance

| Concern | Status |
|---------|--------|
| Public forecasts (`GET /forecasts`) | **Implemented** — latest ingested batch |
| ML forecast ingest (`POST /internal/ml/forecasts`) | **Implemented** — `serviceAuth` |
| Reports + photo upload | **Implemented** — S3 when `S3_BUCKET` set, else local `UPLOAD_DIR`; `photoUrl` stays backend HTTP |
| CNN pending / results / HITL | **Implemented** — pending jobs always carry backend `photoUrl` (no `s3Key`) |
| Health / ready | **Implemented** — `/ready` checks S3 when configured |
| `GET /alerts` | **Stub** — empty OpenAPI v0.1.0 list (clients keep 404-tolerant UX) |
| Durable DB (Postgres) | **Not yet** — JSON files under `HUB_DATA_DIR` survive restart; Postgres later |
| End-user JWT enforcement | **Placeholder** — forecast GETs work without JWT for local verify |

---

## What this service does

### 1. Public API for apps

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/v1/health`, `/v1/ready` | Liveness / readiness (ready checks S3 when set) |
| `GET` | `/v1/forecasts` | Latest district forecasts (filter `horizonDays`) |
| `GET` | `/v1/alerts` | Empty alert list stub (OpenAPI v0.1.0 shape) |
| `GET` | `/v1/forecasts/{districtCode}` | Single-district forecast |
| `POST` | `/v1/reports` | Multipart citizen report + photo |
| `GET` | `/v1/reports`, `/v1/reports/{reportId}` | List / detail |
| `GET` | `/v1/reports/{reportId}/cnn` | CNN analysis on a report |
| `POST` | `/v1/reports/{reportId}/cnn-review` | Authority HITL label correction |

Evidence: `app/api/endpoints/forecast.py`, `reports.py`, `health.py` · tests `tests/test_public_forecasts.py`, `tests/test_reports.py`, `tests/test_hitl.py`.

### 2. Internal ML gateway (`serviceAuth`)

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v1/internal/ml/forecasts` | Accept `ForecastBatch` from `dengue-ml` |
| `GET` | `/v1/internal/ml/photos/pending` | Photos waiting for CNN |
| `POST` | `/v1/internal/ml/cnn-results` | Accept CNN result batch |
| `GET` | `/v1/internal/ml/cnn-reviews/export` | Export HITL reviews for retrain |
| `GET` | `/v1/media/reports/{reportId}/photo` | Serve stored photo bytes to ML |

Evidence: `app/api/endpoints/ml_forecasts.py`, `cnn.py`, `reports.py` · tests `tests/test_forecast.py`, `tests/test_cnn.py`, `tests/test_hitl.py`.

Auth: `Authorization: Bearer <SERVICE_TOKEN>` via `app/core/security.py` / `app/api/deps.py`.

### 3. Photo + CNN orchestration

```mermaid
flowchart LR
  M[dengue-mobile / web] -->|POST /reports| B[dengue-backend]
  B --> U[S3 or UPLOAD_DIR]
  B --> Q[CNN pending queue]
  ML[dengue-ml] -->|GET pending| B
  ML -->|GET photoUrl HTTP| B
  B -->|bytes| U
  ML -->|POST cnn-results| B
  B --> W[dengue-web report CNN]
```

Uploading a report **enqueues** a pending CNN job. Pending items always expose a backend HTTP `photoUrl`; ML should download through `/v1/media/reports/{id}/photo`. `CNN_DELIVERY=pull` (default) keeps today’s poll loop. `CNN_DELIVERY=push` is a reserved hook and does not POST to ML yet.

### 4. Forecast handoff

```mermaid
flowchart LR
  ML[dengue-ml publish] -->|POST /internal/ml/forecasts| B[dengue-backend]
  B --> S[JSON hub store latest batch]
  W[dengue-web] -->|GET /forecasts| B
```

## How we evaluate that it works

| Check | Evidence |
|-------|----------|
| Forecast ingest → public read | `tests/test_forecast.py` + `tests/test_public_forecasts.py` |
| Report upload → pending → CNN result | `tests/test_reports.py`, `tests/test_cnn.py` |
| HITL review + export | `tests/test_hitl.py`, `tests/test_durable_stores.py` |
| S3 PUT/GET + ready | `tests/test_s3_photos.py` (mocked S3 client) |
| Manual smoke | Publish from `dengue-ml`, then `GET /v1/forecasts?horizonDays=7` returns 25 districts |

JSON stores under `data/hub/` (and HITL JSONL) reload on startup. Postgres remains the later production store. HITL and media routes are documented here; they stay outside the OpenAPI `v0.1.0` pin until a deliberate shared bump (ADR 008).

---


### ssg1113 — files

| Path | Role |
|------|------|
| `app/api/endpoints/health.py` | Health / ready |
| `app/api/endpoints/forecast.py` | Public forecast GETs |
| `app/api/endpoints/reports.py` | Reports + HITL + media (coordinate with ML paths) |
| `app/services/report_service.py` | Create/list reports, enqueue CNN |

### Shared — coordinate before editing

`app/main.py`, `app/api/deps.py`, `app/core/config.py`, `app/core/security.py`, `requirements.txt`, future DB migrations.

**Branches:** `backend/ml-…` (ashmax77) · `backend/public-…` (ssg1113). Prefer separate PRs.

---

## Tech stack

| Piece | Choice |
|-------|--------|
| Framework | FastAPI + Uvicorn |
| Validation | Pydantic v2 + pydantic-settings |
| Uploads | python-multipart · Pillow |
| Optional object storage | boto3 (when `S3_BUCKET` set) |
| Tests | pytest + httpx |

See `requirements.txt`.

---

## Pinned contract

**`dengue-shared` tag [`v0.1.0`](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/tree/v0.1.0)** ([ADR 008](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/blob/v0.1.0/docs/decisions/008-lock-openapi-v0.1.0-web-aligns.md)).

Implement only paths in that tag’s `openapi/openapi.yaml`. Bump owners together for a newer tag.

System overview: [`dengue-shared` README](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka#readme).

---

## Local run

```bash
cd dengue-backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # set SERVICE_TOKEN; align with dengue-ml
uvicorn app.main:app --reload --port 8000
```

OpenAPI docs: `http://127.0.0.1:8000/docs`.

### Important env vars (`.env.example`)

| Variable | Purpose |
|----------|---------|
| `API_PREFIX` | Default `/v1` |
| `SERVICE_TOKEN` | Bearer token for `/internal/ml/*` (must match `dengue-ml`) |
| `JWT_SECRET` / `JWT_ALGORITHM` | Reserved for end-user auth |
| `PUBLIC_BASE_URL` | Base used in `photoUrl` returned to ML (reachable from the ML host) |
| `UPLOAD_DIR` | Local photo store / optional cache |
| `S3_*` / `AWS_*` | When `S3_BUCKET` is set, S3 is the photo source of truth |
| `PHOTO_LOCAL_CACHE` | Keep a local copy when S3 is enabled (default `true`) |
| `HUB_DATA_DIR` | JSON durability for reports, pending, CNN, forecasts |
| `CNN_DELIVERY` | `pull` (default) or reserved `push` hook |
| `WEEKLY_*_DROP_PATH` / `ML_INGEST_TRIGGER_URL` | Flow 1 stub paths; script does not call ML |
| `CORS_ORIGINS` | e.g. `http://localhost:3000,http://localhost:8081` |
| `HITL_REVIEWS_DIR` | HITL review persistence directory |

### Weekly ingest stub (flow 1 prep)

`dengue-backend` cannot train or score. Drop weekly files at `WEEKLY_CASES_DROP_PATH` / `WEEKLY_WEATHER_DROP_PATH`, then:

```bash
python -m scripts.weekly_ingest_stub
```

The script only reports whether the drop files exist. It does **not** call `dengue-ml`. Set `ML_INGEST_TRIGGER_URL` later when ML is allowed to change.

---

## Layout

```text
app/
  api/endpoints/   # health, forecast, alerts, ml_forecasts, cnn, reports
  services/        # forecasting, cnn, reports, s3_storage, hitl, image_delivery
  models/          # Pydantic request/response models
  core/            # config, security, logging
tests/             # pytest suite for public + internal paths
scripts/weekly_ingest_stub.py  # weekly drop check; does not call dengue-ml
data/uploads/      # local photos (gitignored content)
data/hub/          # JSON hub stores (gitignored)
```

---

## What this repo does not do

- Train forecasting or CNN models (`dengue-ml`)  
- Host the authority or citizen UIs (`dengue-web`, `dengue-mobile`)  
- Own the canonical OpenAPI source (`dengue-shared`)  

---

## Delivery status

| Item | Status |
|------|--------|
| Forecast ingest + public GET | Done (JSON hub store) |
| Reports + photo + CNN loop | Done (S3 or local; HTTP `photoUrl`) |
| HITL review + ML export | Done (JSONL reload on startup) |
| Alerts API | Empty list stub |
| JWT-enforced public routes | Pending |
| Postgres / durable queue | JSON v1 done; Postgres pending |
| Weekly ML ingest trigger | Stub script/docs only |
| Dockerfile / `scripts/download_models.py` | Scaffold placeholders |
