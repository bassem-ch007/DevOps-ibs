# Deployment — DevOps integration entry point
**Canonical runtime configuration:** [compose.yaml](compose.yaml). **Full specification:** [SYSTEM_SPEC.md](SYSTEM_SPEC.md). **Corrections to implement:** [CORRECTIONS.md](CORRECTIONS.md). **Manual acceptance:** [ACCEPTANCE.md](ACCEPTANCE.md). **Jenkins & image delivery:** [CICD.md](CICD.md).

Service specifications are beside their code: [Gateway](../../services/gateway/SERVICE_SPEC.md), [Transcriber](../../services/transcriber/SERVICE_SPEC.md), [Renderer](../../services/renderer/SERVICE_SPEC.md), [Frontend](../../frontend/SERVICE_SPEC.md). Shared wire contracts: [event wire contract](EVENT_CONTRACT.md).

## Approved deployment (not yet validated)
One Ubuntu VM on Proxmox; one Gateway, one Transcriber, one Renderer; PostgreSQL 17, RabbitMQ 4, one shared `pipeline_work` volume and independent DB/broker volumes; optional Cloudflare Tunnel. Gateway only business DB client and internal Gmail SMTP sender; workers use RabbitMQ and shared files. Broker main queues are q.transcribe, q.render, q.status, q.delivery and corresponding DLQs. English-only, course/discussion, four audio types, max 24,000,000 bytes, 3 attempts, after-SENT file cleanup.

## DevOps ownership
Terraform Proxmox provisioning, Ansible + Vault guest configuration, Jenkins Credentials/tests/build/push immutable SHA images, Compose deployment, Nagios read-only checks. **Academic note:** original specification calls for Vagrant and frontend Dockerfile; Terraform substitution and frontend Cloudflare-only hosting require instructor agreement or compliant deliverable.

## Important behavior
Fresh PostgreSQL **data volume** initializes schema through approved /docker-entrypoint-initdb.d SQL; pg_isready only proves service availability; no automatic Alembic or separate schema validation. Gateway should still accept job HTTP 202 and persist outbox when RabbitMQ is temporarily down; ingress/readiness behavior must be tested. Gmail SMTP acceptance implies SENT, not guaranteed inbox delivery; ambiguous retries may duplicate email; cleanup only after SENT DB commit.

**Execution status:** docs specify the target. Current Compose does not yet implement fresh SQL initialization, private RabbitMQ management monitoring or full frontend. Run [ACCEPTANCE.md](ACCEPTANCE.md) manually before release. No recorded E2E success is claimed here.
