# Decision register — 32/32 explicitly approved
**Date:** 2026-12-02. *Approved design != implemented behavior*.
| ID | Decision |
|---|---|
| Q01 | English-only MVP throughout API, workers and UI; no language selector. |
| Q02 | Render type strictly course or discussion. |
| Q03 | Four upload extensions mp3, wav, m4a, flac only. |
| Q04 | Exactly 24 MB decimal (24,000,000 bytes), HTTP 413 for larger uploads. |
| Q05 | Persist upload job + outbox transaction and return 202 during RabbitMQ outage; retry later. |
| Q06 | Markdown result only via SMTP registered email; status via UI; no preview/download. |
| Q07 | Five tables only: users, sessions, jobs, outbox_events, processed_events. |
| Q08 | Strict attempt-aware, stage-safe state machine with terminal protection, duplicate handling. |
| Q09 | RETRY_PENDING retains PROCESSING/current stage; bounded safe error_code until recovery. |
| Q10 | No automatic DB row cleanup or retention expiry for MVP; monitor storage. |
| Q11 | No automatic Alembic migrations; originally controlled/manual DB schema intent. Q28 refines fresh-volume bootstrap. |
| Q12 | Nagios independently queries aggregate PostgreSQL monitoring views through restricted read-only role and RabbitMQ management read-only API; Gateway HTTP health only. |
| Q13 | Preserve all existing schema-v1 RabbitMQ payload fields, including legacy extras; do not refactor. |
| Q14 | Preserve topic pipeline.events, direct pipeline.dlx, 4 durable quorum main queues and 4 quorum DLQs, x-delivery-limit=2. |
| Q15 | Three total processing attempts with bounded backoff for workers and Gateway; DLQ on final failure. |
| Q16 | At-least-once idempotent replay; validate and reuse atomic files, confirmed republish, protected Gateway state. |
| Q17 | Confirmed job.status FAILED before DLQ for attributable failed jobs; malformed unidentifiable events directly DLQ. |
| Q18 | Nagios flags stale jobs; operators investigate; no automatic stale-job recovery/timeouts to FAILED. |
| Q19 | Gmail SMTP production and actual Gmail SMTP controlled integration tests; account/App Password configuration. |
| Q20 | SMTP asynchronous supervisor inside sole Gateway, no extra worker/container/queue. |
| Q21 | Retryable per-job audio/transcript/result cleanup after email SENT commit; preserve DB records. |
| Q22 | Automatic stale SENDING Gmail retry, accepting rare duplicates; stable Message-ID does not prevent duplicates. |
| Q23 | Existing authentication and Origin/header CSRF implementation unchanged; document limitations. |
| Q24 | Preserve existing container users; fix shared-volume permissions only if testing shows issues. |
| Q25 | Ansible Vault for deployment secrets, Jenkins Credentials for CI/CD, secure Compose injection. |
| Q26 | Canonical deployment/compose.yaml; retire services/docker-compose.yaml and stale references. |
| Q27 | Build 3 existing Dockerfiles; Jenkins unit/build gate; push 3 Docker Hub images tagged by same Git commit SHA. |
| Q28 | Fresh PostgreSQL volume uses container init SQL, then availability health check; no separate schema verification, no automatic Alembic. Existing populated volumes do not re-run initialization. |
| Q29 | 1 Gateway (1 Uvicorn worker), 1 Transcriber (1 job), 1 Renderer (1 job) on Proxmox Ubuntu VM. |
| Q30 | Terraform Proxmox VM + Ansible config + Jenkins CI/CD; explicit Vagrant academic deviation still unresolved. |
| Q31 | Jenkins mandatory unit tests + successful Docker builds, no mandatory full integration gate. |
| Q32 | Manual full audio-to-Gmail success and resilience tests, RabbitMQ failure, replay, retries, DLQ, SMTP, cleanup, authorization and Nagios before release acceptance. |
## Critical consistency notes
Q11's rejection of *automatic migrations* remains true; Q28 deliberately allows SQL bootstrap in a **new** PostgreSQL data volume as part of container initialization. Do not add migration jobs. Q13 preserves event payloads, although their extra keys remain unused by workers; improving Q08 retry semantics must be backward compatible. Q23 rejects new CSRF mechanisms this MVP despite documented limitations. Q31 does **not** make Q32 unnecessary: manual evidence is mandatory.
