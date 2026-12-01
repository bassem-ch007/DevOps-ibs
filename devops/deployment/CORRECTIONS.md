# Deployment — source-to-approved requirement differences
**Static read of main, 2026-12-02.** This is an actionable DevOps handoff; status is NOT IMPLEMENTED until verified. [System spec](SYSTEM_SPEC.md).
| ID | Actual file/behavior | Required change | Check |
|---|---|---|---|
| DEP-01 P0 | `compose.yaml` Postgres mounts only postgres_data; no initialization SQL | Add reviewed init SQL mount under /docker-entrypoint-initdb.d; exactly five tables and indexes; no automatic Alembic or separate schema gate | Fresh-volume initialization; pg_isready; Gateway DB smoke |
| DEP-02 P0 | `services/docker-compose.yaml` incomplete with missing Gateway/postgres and wrong paths | Retire/remove alternate (do not deploy it); canonical compose only | `docker compose -f devops/deployment/compose.yaml config` |
| DEP-03 P0 | Gateway config default max file=25MiB; no Compose size alignment | Explicit 24,000,000 byte config and align worker defense | Uploaded 24MB pass / >24MB 413 |
| DEP-04 P0 | Gateway /health/ready depends on RabbitMQ and cloudflared condition service_healthy | Test broker outage with ingress still working for accepted uploads; adjust routing/health semantics without dropping outage tolerance | RabbitMQ down, browser POST still 202 |
| DEP-05 P1 | `rabbitmq:4-alpine` lacks enabled management API | Enable private management plugin/image with read-only Nagios user; do not expose public ports | Authenticated least-privilege management API |
| DEP-06 P1 | Generic SMTP vars, no Gmail deployment policy | smtp.gmail.com:587 STARTTLS, protected App Password, controlled real Gmail tests | SMTP acceptance/SENT/cleanup |
| DEP-07 P1 | `compose.yaml` service users differ; legacy worker docs demand UID1000 for Gateway | Preserve actual users; test shared volume access; fix only if failures | End-to-end cross-container read/write |
| DEP-08 P1 | Canonical images use IMAGE_TAG variable but pipeline absent | Jenkins builds three existing Dockerfiles and pushes identical immutable commit SHA tag; Ansible deploys tag | Trace tag to commit; rollback |
| DEP-09 P1 | Missing frontend image in deployment; frontend planned on Cloudflare Workers | Academic Dockerfile/container requirement or explicit exemption | Built frontend container / signed exception |
| DEP-10 P1 | Older README/SYSTEM_ARCHITECTURE notes recommended automatic migrations or UID change | Root and folder-local specs now authoritative; update old guidance to avoid conflict | Doc review |
| DEP-11 P1 | No full integrated runtime evidence | Execute detailed [ACCEPTANCE.md](ACCEPTANCE.md) manually | Test evidence pass/fail |
| DEP-12 conflict | Project academic brief explicitly requires Vagrant, Q30 selected Terraform | Obtain instructor substitution approval or separate Vagrant deliverable | Documented approval/compliance |
