# Shared application contracts — agreed mock baseline

These are **interface examples** for backend, frontend and DevOps collaboration; they are not executable code, definitive schemas or verified API implementation. Keep compatible when working on each branch; changes require a reviewed contract PR.

## HTTP endpoints (Gateway is the only public backend)

| Method | Path | Request / response |
| --- | --- | --- |
| POST | `/auth/login` | email/password; sets Secure HttpOnly JWT cookie |
| POST | `/auth/logout` | clear/revoke cookie |
| GET | `/auth/me` | authenticated user (registered email) |
| POST | `/auth/register` | optional account creation |
| POST | `/jobs` | multipart audio + allowlisted `render_type`; HTTP 202 `{job_id,status:"QUEUED"}` |
| GET | `/jobs/{id}` | owner-only job status, stage, email_status, bounded error_code |
| GET | `/health/live`, `/health/ready` | minimal monitoring probes |

**No Markdown preview, download URL or `/jobs/{id}/download` endpoint.** Final result goes exclusively as an SMTP attachment to registered user's email.

## RabbitMQ contract

Durable topic exchange `pipeline.events`:

| Routing key | Queue | Producer | Consumer |
| --- | --- | --- | --- |
| `audio.ready` | `q.transcribe` | Gateway | Transcriber |
| `transcript.ready` | `q.render` | Transcriber | Renderer |
| `document.ready` | `q.delivery` | Renderer | Gateway |
| `job.status` | `q.status` | Transcriber + Renderer | Gateway |

Event envelope common: `event_id` (unique), `event_type`, `job_id`, `schema_version` (integer), `attempt` (integer >=1), `created_at` (UTC ISO8601).

- `audio.ready`: adds `render_type` and normalized `audio_filename` (workers cannot fetch metadata from PostgreSQL).
- `transcript.ready`: adds `render_type`.
- `document.ready`: job ID sufficient; output file path is fixed by workspace contract.
- `job.status`: adds `stage`, `status` (`STARTED`, `SUCCEEDED`, `RETRY_PENDING`, `FAILED`), and `error_code` (nullable, bounded). Gateway persists the status with job ownership; workers have **no database credentials**.

Job state transitions must not regress due to reordered status events. Gateway is sole owner of PostgreSQL migrations and job/user/session schemas. RabbitMQ is delivery coordination, not a permanent audit log. In the simplified three-container architecture, gateway supervises internal status+delivery consumers and its own durable publisher/reconciliation; workers use publisher confirms before ACK, idempotency and retry/DLQ. Concrete queue declaration, schemas and timeout numbers must be agreed in backend implementation.

## File contract

Single shared Docker named volume `pipeline_work` mounted as `/workspace` to gateway/transcriber/renderer. Per-job paths:

```text
/workspace/gateway/<job_id>/<validated_audio_filename>
/workspace/transcriber/<job_id>/transcript.txt
/workspace/renderer/<job_id>/result.md
```

No RabbitMQ event carries raw data, user email or arbitrary file paths. Files must be atomically written and handled with safe per-job IDs. Gateway sends Markdown via SMTP, then cleans up according to the configured policy. Credentials go through runtime environment/Ansible Vault, never git.

See [event examples](examples/README.md) and [deployment guide](../../deployment/README.md).
