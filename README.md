# dengue-backend

API and orchestration service for the Dengue Early-Warning system.

This FastAPI (or equivalent) backend is the hub between citizens, authorities, storage, and ML. It exposes APIs, routes media, and delivers model results without owning training itself.

## What this repo does

- **Public / internal APIs** — Forecast, citizen reports, CNN-related endpoints, and health checks for web and mobile.
- **Citizen photo flow** — Accept uploads from `dengue-mobile`, store them in S3, and make them available to `dengue-ml` for CNN analysis when requested.
- **ML results gateway** — Receive prediction and CNN outputs from `dengue-ml` and serve them to `dengue-web` (and mobile notifications where needed).
- **Auth, config, and logging** — Centralize security and runtime configuration for the apps that call this service.
- **Model artifact loading** — Download specific exported model versions at deploy or startup for inference-facing paths when required.

## What this repo does not do

- Train forecasting or CNN models (that stays in `dengue-ml`)
- Own the long-term UI for authorities (`dengue-web`) or citizen capture UX (`dengue-mobile`)
- Act as the canonical contract store (API shape is aligned with `dengue-shared`)
