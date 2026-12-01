# Jenkins CI/CD — integration with Terraform, Ansible and Docker Hub
**Agreed architecture, not implemented in current merged main.** DevOps team owns pipeline; application owners supply tests and Dockerfiles.
## Responsibilities
Terraform manages only Proxmox Ubuntu VM lifecycle from independent admin environment; do not let an in-VM Jenkins agent accidentally destroy its own VM. Ansible provisions OS/Docker/network/config, Vault-backed deployment secrets and Compose app; Jenkins builds/tests/publishes and triggers reviewed Ansible deployment. Nagios checks runtime independently.
## Required pipeline stages
1. Checkout reviewed source commit from main (or PR branch for tests).
2. Run each application service's **unit tests** (mandatory; fail-fast). Preserve existing authentication regressions, transcriber/renderer tests; frontend test gate not agreed but may be documented once implemented.
3. **Build all three Dockerfiles** using their real paths (`services/gateway/Dockerfile`, `services/transcriber/transcript_service/Dockerfile`, `services/renderer/Dockerfile`); failed build blocks release.
4. Push to Docker Hub only if unit tests/builds pass; images `devops-ibs-gateway`, `devops-ibs-transcriber`, `devops-ibs-renderer` tagged with same full Git commit SHA. Never deploy mutable latest as sole provenance.
5. Inject approved tag into canonical devops/deployment/compose.yaml via Ansible and deploy, using secured credentials. Smoke checks are sensible, but **full integration is manual**, not mandated as a Jenkins gate.
6. Roll back by redeploying an earlier approved set of three SHA tags; do not auto-migrate database.
## Secrets
Ansible Vault holds runtime DB, AMQP, JWT, Groq, Gmail App Password, tunnel token. Jenkins Credentials holds CI SCM, Docker Hub, SSH/Vault access; never echo secrets, store state files or plaintext .env in Git. Lock down target-generated environment files.
## Non-goals
No new app containers for email/outbox, no Vagrant auto-substitution claims, no automatic Alembic, no mandatory live Groq/Gmail test on every commit, no Kubernetes.
## Acceptance
Jenkinsfile present and verified; unit/build failures stop publication; SHA tags traced to sources; Ansible repeatedly deploys same stack; manual [ACCEPTANCE.md](ACCEPTANCE.md) evidence covers real services and resilience.
