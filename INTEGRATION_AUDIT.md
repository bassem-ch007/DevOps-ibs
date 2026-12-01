# DevOps-ibs — Full Repository Consistency Audit

**Audit date:** 2026-12-01. **Reference branch:** merged `main` at `a6e201dd65d49c484d8274fcbcd73eac2074e9c6` before documentation-only corrections. Checked tracked tree (174 entries), service source/consumer/policies, root/shared/deployment/Gateway docs, environment samples and Dockerfiles, migrations, and documented test locations. The findings below come from **static source inspection**, not live RabbitMQ, PostgreSQL, SMTP, Proxmox or Jenkins execution. “No evidence” is **not** a failed test. Do not claim green end-to-end tests.

## Audit verdict

**Integration is not release-ready.** Core backend, Transcriber and Renderer implementations exist; the merged workers are now consistent with `shared/contracts` (unlike old pre-merge Gateway handoff). The largest remaining risks are unfinished DevOps automation and runtime checks, one incomplete duplicate Compose file, stale docs, Gateway status transition semantics, and untested persistence/SMTP behavior.

### Priority 0 / 1 — fix before integrated demo

| ID | Severity | Source and observed issue | Corrective action / owner | Done when |
| --- | --- | --- | --- | --- |
| G-01 | HIGH | `services/gateway/app/jobs/service.py` uses rank>=current for any event when not terminal; a `RENDERING FAILED` after same-stage `SUCCEEDED` is still applied as FAILED if `document.ready` has not yet marked completed. No attempt/version ordering or explicit stage SUCCEEDED semantics. | Gateway: build explicit transition table/attempt semantics; ignore stale failures after success, test out-of-order status/document events. | Unit + real-broker tests cover success-then-late-failure, duplicate, retries, old STARTED and terminal success. |
| G-02 | HIGH | `deployment/compose.yaml` starts Gateway but has no explicit Alembic migration job; `services/gateway/Dockerfile` copies `app` and `pyproject.toml` but **not** `migrations` or `alembic.ini`. Fresh DB cannot be initialized using this runtime image alone. | DevOps + Gateway: add explicit migration artifact/image/one-shot job and gate Gateway start until success. Do not rewrite old revisions. | Fresh DB boots all tables/indexes, repeated deploy safe, auth tests retained. |
| D-01 | HIGH | `services/docker-compose.yaml` is an incomplete alternate: postgres commented out, no gateway, broken `./transcript_service` and `./render` build contexts relative to `services/`, plus a test profile that is not the canonical deployment. | DevOps: use ONLY `deployment/compose.yaml`; archive/remove/repair alternate after owners agree; CI validates canonical compose. | One reproducible Compose command, correct image build contexts and service graph. |
| T-01 | HIGH | No recorded successful E2E with merged Gateway + workers + broker + PostgreSQL + SMTP. Worker tests exist, but isolated tests do not prove the integrated pipeline. | Gateway, workers, DevOps: run integration suite with real broker/DB and dummy SMTP; synthetic small audio, controlled Groq. | Job proceeds QUEUED→TRANSCRIBING→RENDERING→COMPLETED, SMTP accepted and status-only polling. |
| G-03 | MEDIUM | Gateway `POST /jobs` accepts form language `en/fr/ar/es/de` and puts it in an extra event key, while merged Transcriber uses a global `TRANSCRIPTION_LANGUAGE=en` and merged Renderer English-only policy. | Gateway + frontend: enforce English-only input/output for MVP or design agreed multi-language support end-to-end. | API and UI don't imply unsupported languages; language test demonstrates agreed behavior. |
| G-04 | MEDIUM | Gateway audio.ready payload still contains obsolete `file_path`, `language`, `input_type`, `output_type`; merged worker schema only consumes render_type/audio_filename; Gateway implementation document asserts old worker incompatibility and “missing transcriber status” (now false). | Gateway: remove obsolete fields after positive contract test; update docs/fixtures. | Example JSON matches emitted messages and worker Pydantic acceptance, no accidental optional feature promise. |
| G-05 | MEDIUM | `app/pipeline.py` claims restart-safe broker supervision, but reconnect lifecycle and callback reuse/consumer restart behavior require actual disconnect and recovery tests. For deliveries, re-publishing with attempt+1 uses same event_id; `processed_events` dedup relies on when successful transactions were committed. | Gateway: test robust reconnect, cancel/shutdown, duplicate event processing, DLQ, and broker disconnect between confirm and DB mark. | No message loss, no infinite retries, consistent DB statuses after restart. |
| G-06 | MEDIUM | Gateway `app/pipeline.py` can send email after a `document.ready` event, but SMTP lease retry with stale SENDING and ambiguous remote acceptance may generate duplicate email; cleanup scheduler/retention not implemented. | Gateway: establish explicit at-least-once delivery contract, cleanup retention, negative tests; no exactly-once promises. | Restart/SENDING tests and attachment retention/cleanup pass. |
| G-07 | MEDIUM | `app/api/routes/jobs.py` uses extension+short signature only (not decode), direct file staging and SQL transaction. No complete integration test for DB error cleanup, 25 MiB cap, malformed input and auth/CSRF. | Gateway: add tests with temp workspace/real DB; test processing failure reported by Transcriber. | Invalid uploads cannot create orphan jobs; good uploads have one durable outbox record. |

### Documentation and product drift

| ID | Severity | Where | Finding and fix |
| --- | --- | --- | --- |
| DOC-01 | MEDIUM | root `README.md`, `deployment/README.md` | Claim all Python images/code “not implemented”; now obsolete. Update to separate implemented source from unverified deployment. |
| DOC-02 | MEDIUM | `services/gateway/GATEWAY_IMPLEMENTATION.md` | References old pre-merge worker field contract, `transcriber/<job_id>.txt`, missing transcriber status; now wrong. Replace with merged-code facts; preserve auth instructions. |
| DOC-03 | MEDIUM | `deployment/README.md` | Equates `COMPLETED` with accepted SMTP; correct: processing SUCCEEDED/COMPLETED, **independent** email_status=SENT means provider accepted. |
| DOC-04 | LOW | root `README.md` | Says working `backend` branch; actual feature branch is `feature/backend`; old integration skeleton claim must be revised. |
| DOC-05 | LOW | Shared contracts vs gateway emitted JSON | Shared JSON examples reflect current workers. Remove extra obsolete Gateway event keys and align upload language policy. |
| DOC-06 | LOW | Two Compose definitions | Repo must explicitly designate canonical `deployment/compose.yaml`; don't mistake `services/docker-compose.yaml` for production deployment. |

### DevOps missing deliverables

| ID | Priority | Evidence in merged tree | Required |
| --- | --- | --- | --- |
| DEV-01 | HIGH | `infrastructure/terraform` has README and a tfvars example, no `.tf` | Provider/version pins, Proxmox VM definition, cloud-init, state safety, variables, outputs, validation. |
| DEV-02 | HIGH | `infrastructure/ansible` only README | Inventory, idempotent Docker/Jenkins/Nagios/Tailscale/cloudflared guest setup, encrypted secrets, deployment role. |
| DEV-03 | HIGH | No Jenkinsfile in merged tree | Build/test gateway + both workers, images, SHA tags to Docker Hub, secrets, deploy rollback, smoke tests. |
| DEV-04 | HIGH | `infrastructure/monitoring` only README | Nagios config and plugins for host, Docker, gateway ready, DB, RabbitMQ queues/DLQ, outbox/stuck jobs, SMTP, tunnel/Jenkins. |
| DEV-05 | HIGH | `frontend` contains only scaffolding/README files | Browser auth, upload form, owner-only job polling and email status UI; avoid JS JWT storage. |
| DEV-06 | MEDIUM | `deployment/compose.yaml` consumes images by namespace/tag; no dedicated one-shot migrations or source-build orchestrator | Specify exact three image build contexts, migration release gate, startup order and verification commands. |
| DEV-07 | MEDIUM | Academic brief requests Vagrant; Terraform substitution recorded without verified instructor approval | Obtain approval or satisfy Vagrant requirement. |
| DEV-08 | MEDIUM | Proxmox host has constrained memory vs Jenkins+Nagios+Docker+DB+broker | Resource/CPU/storage and memory budget, sequential builds and monitoring overhead measurements. |

## Contract consistency matrix (merged code)

| Boundary | Confirmed by code | Status |
| --- | --- | --- |
| Gateway upload → Transcriber `audio.ready` | `render_type`, `audio_filename` match Transcriber model; extras are superfluous | Compatible with cleanup needed |
| Transcriber → Renderer `transcript.ready` | Both use `render_type` and fixed transcript path `transcriber/<id>/transcript.txt` | Aligned by inspection |
| Renderer → Gateway `document.ready` | Both use job ID and fixed `renderer/<id>/result.md`; Gateway checks file | Aligned by inspection |
| Workers → Gateway `job.status` | Both workers publish STARTED/SUCCEEDED/RETRY_PENDING/FAILED and stage values; Gateway accepts them | Aligned payload, transition ordering caveat G-01 |
| RabbitMQ topology | `pipeline.events` TOPIC, `pipeline.dlx` DIRECT, quorum queues with DLQ and x-delivery-limit=2 | Aligned declarations by inspection; runtime redeclare test needed |
| PostgreSQL ownership | Only Gateway Compose receives `DATABASE_URL`; workers do not | Aligned |
| Shared filesystem | Fixed `gateway/<id>/source.*`, `transcriber/<id>/transcript.txt`, `renderer/<id>/result.md` | Aligned by merged worker storage modules |
| SMTP semantics | `email_status` separate, Gateway sends MIME attachment to users.email | Aligned design; ambiguous delivery and retry tests needed |
| Auth and frontend | Gateway auth implemented; frontend only scaffold | Frontend incomplete |
| Deployment automation | Compose template exists; Terraform/Ansible/Jenkins/Nagios implementations absent | DevOps incomplete |

## Release verification matrix (not yet executed)

These are **required checks**, not results:

1. **Static/unit:** `pytest -q` and `ruff check` independently for `services/gateway`, `services/transcriber/transcript_service` and `services/renderer`. Check any environment fixtures; run tests under Python 3.12.
2. **Migrations:** PostgreSQL 17 disposable DB, `alembic upgrade head`, verify all five tables, unique/index constraints and auth login against migrated schema, then repeat on same DB; no schema drift.
3. **Build:** `docker build -t devops-ibs-gateway:test services/gateway`; similarly Transcriber from `services/transcriber/transcript_service` and Renderer from `services/renderer`. Fix any build or UID/permissions issues.
4. **Canonical Compose:** use `docker compose --env-file deployment/.env -f deployment/compose.yaml config --quiet`, then deploy tagged images after migrations; `services/docker-compose.yaml` is NOT the canonical Compose.
5. **E2E success:** mock Groq first, test real broker+DB+Mailpit; authenticate, upload, one-row job+outbox, transcript, Markdown, SMTP, frontend status, no download route.
6. **E2E resilience:** broker down during submission, reconnect and outbox replay, duplicate/late status, transcriber/renderer crashes, DLQ, SMTP timeout, restart while SENDING, no accidental multiple jobs.
7. **Security:** cookie flags, origin and CSRF behavior, user A cannot inspect B's job, malformed file/path, oversized upload, secrets absent from logs/artifacts, no open DB/AMQP ports.
8. **DevOps:** validate Terraform plan and guest boot, Ansible idempotency, Jenkins pipeline against test services, Nagios checks, Cloudflare/Tailscale access, image rollback, VM CPU/RAM measurements.
9. **Documentation:** Mermaid diagrams render; links resolve; instructions match runtime paths, worker schemas, Compose service names and enabled features.

## Next execution sequence

**Phase A — make integration truthful:** correct stale docs and Gateway payload/language policy; fix G-01 and add ordering tests; add real PostgreSQL+broker+SMTP integration CI job. Owner: Gateway + worker collaborators.

**Phase B — DevOps foundation:** Terraform/Vagrant decision, Ubuntu VM, Docker Compose prerequisites, Vault/Ansible, image build matrix and migration gate. Owner: DevOps.

**Phase C — automated release and observability:** Jenkins, Docker Hub SHA tags, controlled Compose deployment, Cloudflare Tunnel, Nagios checks (broker, jobs, outbox, SMTP, VM). Owner: DevOps.

**Phase D — finish frontend and validate E2E:** Cloudflare frontend, auth/upload/status UI, synthetic success/failure, operational runbook, demo evidence. Owner: frontend + all services.

**Out of scope for this audit commit:** rewriting Sofien's authentication, changing worker Groq prompts or event semantics, updating Terraform configs without tested Proxmox access, deploying to any VM, or claiming any tests passed.
