# Shared contracts

Shared schemas and stable conventions, **not shared business logic**. Backend and frontend agree on HTTP endpoints and status responses; three Python services agree on event messages and workspace paths.

## HTTP (draft)

- `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` and optionally `POST /auth/register`.
- `POST /jobs`: multipart `audio` + allowlisted `render_type`; returns HTTP 202 + `job_id`.
- `GET /jobs/{id}`: owner-only `status`, `stage`, `email_status`, `error_code` **without document content**.
- `GET /health/live`, `GET /health/ready` for operational checks.
- **No** `GET /jobs/{id}/download`.

## RabbitMQ

Exchange `pipeline.events` (topic). `audio.ready` -> `q.transcribe` -> transcriber; `transcript.ready` -> `q.render` -> renderer; `document.ready` -> `q.delivery` -> gateway.

Minimal envelope: `event_id`, `job_id`, `event_type`, `schema_version`, `attempt`, `created_at`. Files travel through one mounted `pipeline_work` volume, not the broker.

Broker topology declaration, delivery retries, outbox reconciliation and error codes are **application responsibilities**. Contract schemas should be versioned and tested before merging.
