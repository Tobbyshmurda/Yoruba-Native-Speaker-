# Backend starter contract

The frontend is deployed independently as a static website. Implement the API described in [the integration guide](../docs/INTEGRATION.md). A production backend must include authentication, private object storage, background jobs, database migrations, model lifecycle management and GPU inference where required.

Recommended stack: FastAPI, PostgreSQL, Redis/Celery, S3-compatible storage and PyTorch. Never store production provider credentials in frontend JavaScript or browser localStorage.

The UI expects `GET /health`, `POST /v1/linguistics/analyse` and `POST /v1/speech/generate` using the contracts in the integration guide. The training upload endpoint is specified there as multipart/form-data.
