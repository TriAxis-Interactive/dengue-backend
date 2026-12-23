# dengue-backend

API and orchestration hub for the **Dengue Early-Warning** system (Sri Lanka).

This FastAPI service sits between citizens, health authorities, object storage, and ML. It accepts citizen reports, mediates photo access for CNN jobs, ingests forecast and CNN batches from `dengue-ml`, and serves public reads to `dengue-web` / `dengue-mobile`.

**It does not train models.** Training and batch inference live in [`dengue-ml`](https://github.com/TriAxis-Interactive/dengue-ml). API shapes are pinned to [`dengue-shared` `v0.1.3`](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/tree/v0.1.3) (officer triage; [ADR 014](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/blob/v0.1.3/docs/decisions/014-openapi-v0.1.3-triage.md)).

---

## At a glance

| Concern | Status |
|---------|--------|
| Public forecasts (`GET /forecasts`) | **Implemented** — latest ingested batch; officer JWT |
| ML forecast ingest (`POST /internal/ml/forecasts`) | **Implemented** — `serviceAuth` |
| Reports + photo upload | **Implemented** — citizen or officer JWT; S3 when `S3_BUCKET` set, else local `UPLOAD_DIR`; `photoUrl` stays backend HTTP |
| CNN pending / results / HITL | **Implemented** — pending jobs always carry backend `photoUrl` (no `s3Key`) |
| Health / ready | **Implemented** — `/ready` checks S3 when configured |
| `GET /alerts` | **Implemented** — derived from latest forecast batch (`very_high`→`critical`, `high`→`warning`) |
| Officer triage | **Implemented** — `PATCH /reports/{id}` and `PATCH /alerts/{id}` |
| Durable DB (Postgres) | **Implemented** — JSON files under `HUB_DATA_DIR` by default; Postgres when `DATABASE_URL` is set |
| End-user JWT enforcement | **Implemented** — `POST /auth/login`; citizen or officer on reports/alerts; officer on forecasts and HITL |

---

## What this service does

### 1. Public API for apps

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v1/auth/login` | Citizen or officer login (`{username, password}`) |
| `GET` | `/v1/health`, `/v1/ready` | Liveness / readiness (ready checks S3 when set) |
| `GET` | `/v1/forecasts` | Latest district forecasts (officer JWT; filter `horizonDays`) |
| `GET` | `/v1/alerts` | Alerts derived from the latest forecast batch (citizen or officer JWT) |
| `GET` | `/v1/forecasts/{districtCode}` | Single-district forecast (officer JWT) |
| `POST` | `/v1/reports` | Multipart citizen report + photo (citizen or officer JWT) |
| `GET` | `/v1/reports`, `/v1/reports/{reportId}` | List / detail (citizen or officer JWT) |
| `GET` | `/v1/reports/{reportId}/cnn` | CNN analysis on a report (citizen or officer JWT) |
| `POST` | `/v1/reports/{reportId}/cnn-review` | Authority HITL label correction (officer JWT) |
| `GET` | `/v1/media/reports/{reportId}/photo` | Stored photo bytes (unauthenticated) |

Evidence: `app/api/endpoints/forecast.py`, `reports.py`, `health.py` · tests `tests/test_public_forecasts.py`, `tests/test_reports.py`, `tests/test_hitl.py`.

### 2. Internal ML gateway (`serviceAuth`)

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/v1/internal/ml/forecasts` | Accept `ForecastBatch` from `dengue-ml` |
| `GET` | `/v1/internal/ml/photos/pending` | Photos waiting for CNN |
| `POST` | `/v1/internal/ml/cnn-results` | Accept CNN result batch |
| `GET` | `/v1/internal/ml/cnn-reviews/export` | Export HITL reviews for retrain |
| `GET` | `/v1/media/reports/{reportId}/photo` | Serve stored photo bytes to ML |

Evidence: `app/api/endpoints/ml_forecasts.py`, `cnn.py`, `reports.py` · tests `tests/test_forecast.py`, `tests/test_forecast_retries.py`, `tests/test_cnn.py`, `tests/test_hitl.py`.

Identical forecast retries are idempotent. A conflicting or older weekly batch is rejected so a later publication does not rewrite history. Public forecast reads stay on the existing OpenAPI contract.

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

JSON stores under `data/hub/` (and HITL JSONL) reload on startup. Postgres remains the later production store. HITL and media routes are in OpenAPI `v0.1.1` (ADR 012). Login is OpenAPI `0.1.2` (ADR 013).

---


### Public API files

| Path | Role |
|------|------|
| `app/api/endpoints/health.py` | Health / ready |
| `app/api/endpoints/forecast.py` | Public forecast GETs |
| `app/api/endpoints/reports.py` | Reports + HITL + media (coordinate with ML paths) |
| `app/services/report_service.py` | Create/list reports, enqueue CNN |

### Shared — coordinate before editing

`app/main.py`, `app/api/deps.py`, `app/core/config.py`, `app/core/security.py`, `requirements.txt`, future DB migrations.

**Branches:** `backend/ml-…` · `backend/public-…`. Prefer separate PRs.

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

**`dengue-shared` tag [`v0.1.3`](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/tree/v0.1.3)** — officer report/alert triage ([ADR 014](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/blob/v0.1.3/docs/decisions/014-openapi-v0.1.3-triage.md)) on top of login ([ADR 013](https://github.com/TriAxis-Interactive/dengue-aware-Sri-Lanka/blob/v0.1.3/docs/decisions/013-openapi-v0.1.2-login.md)).

Local live demo without dengue-ml:

```bash
python -m scripts.seed_demo
```

Or set `DENGUE_SEED_DEMO=true` so an empty reports store is seeded on startup.

Implement only documented OpenAPI paths. Bump owners together for a newer tag.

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

Docker:

```bash
docker build -t dengue-backend:local .
docker run --rm -p 8000:8000 dengue-backend:local
```

### Important env vars (`.env.example`)

| Variable | Purpose |
|----------|---------|
| `API_PREFIX` | Default `/v1` |
| `SERVICE_TOKEN` | Bearer token for `/internal/ml/*` (must match `dengue-ml`) |
| `JWT_SECRET` / `JWT_ALGORITHM` / `JWT_EXPIRES_SECONDS` | HS256 user JWTs; default lifetime 12 hours (`43200`) |
| `OFFICER_*` / `CITIZEN_*` | Env-seeded login users for `POST /auth/login` |
| `PUBLIC_BASE_URL` | Base used in `photoUrl` returned to ML (reachable from the ML host) |
| `UPLOAD_DIR` | Local photo store / optional cache |
| `S3_*` / `AWS_*` | When `S3_BUCKET` is set, S3 is the photo source of truth |
| `PHOTO_LOCAL_CACHE` | Keep a local copy when S3 is enabled (default `true`) |
| `HUB_DATA_DIR` | JSON durability for reports, pending, CNN, forecasts, alerts |
| `DATABASE_URL` | Optional Postgres URL; empty keeps the JSON hub |
| `DENGUE_SEED_DEMO` | `true` seeds synthetic reports/forecasts/CNN when the reports store is empty |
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
  api/endpoints/   # health, auth, forecast, alerts, ml_forecasts, cnn, reports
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
| Alerts API | Done (rebuilt on forecast ingest) |
| JWT-enforced public routes | Done (`POST /auth/login` + role gates) |
| Postgres / durable queue | JSON default; Postgres when `DATABASE_URL` set |
| Weekly ML ingest trigger | Stub script/docs only |
| Dockerfile | FastAPI image runs uvicorn on port 8000 |
