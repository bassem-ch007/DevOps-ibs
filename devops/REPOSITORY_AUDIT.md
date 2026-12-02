# DevOps-ibs — repository structure & preservation audit
**Audit date:** 2026-12-02. **Comparison baseline:** `main@b18816869bb095754186069e0edd78ffb6bdb2d9` (before DevOps-folder restructuring). **Method:** live GitHub tree and compare API; fetched Markdown documents and all tracked Python files for old `shared/` references; source/config static inspection. **No Docker, CI, Groq, SMTP, Proxmox, or infrastructure runtime was executed.**
## Requested structural changes and outcome
| Requirement | Static result |
|---|---|
| One DevOps directory | `devops/` exists |
| Deployment under DevOps | `devops/deployment/` contains original `compose.yaml` and `.env.example`, docs, acceptance/CI/CD |
| Infrastructure under DevOps | `devops/infra/terraform/`, `devops/infra/ansible/`, `devops/infra/monitoring/` exist |
| Terraform work preserved | Original `terraform.tfvars.example` unchanged (git rename with 0 lines changed); `SPEC.md` and `CORRECTIONS.md` retained, README expanded |
| No `shared/` | All six old `shared/contracts/` documentation/example files removed; no `shared/` path remains in tracked tree |
| Event contract retained | New `devops/deployment/EVENT_CONTRACT.md` documents schema-v1 exchange, queues, compatibility fields and JSON event examples. No Python event model changed |
| Root documentation and Notion | Root PRD/README links updated; approved Notion PRD uses new DevOps paths |
| Preserve collaborators' implementation | GitHub compare shows **zero content edits** to `services/**/*.py`, tests, worker/Gateway Dockerfiles, `services/docker-compose.yaml`, model config, or `frontend/src`. `devops/deployment/compose.yaml` is a pure rename of `deployment/compose.yaml` with 0 content changes |
| Ensure doc links | Relative Markdown links in root, app service, frontend, original docs and moved DevOps Markdown were checked against the tracked tree; no broken tracked-relative Markdown paths found |
## Shared-contract dependency safety
All tracked Python files under `services/gateway/`, `services/renderer/`, `services/transcriber/` were inspected for `shared/` usage or imports. **No runtime code imports/opens `shared/contracts`**. Historical comments/docstrings that *mention* `shared/contracts` remain untouched deliberately:
- `services/renderer/app/config.py`, `app/policies.py`, `app/schemas.py`
- `services/renderer/tests/test_schemas.py`
- `services/transcriber/transcript_service/app/config.py`, `app/schemas.py`
Those comments should be updated by their owners later; they are not imports or runtime dependencies. Python unit tests have **not** been executed after removing examples.
## Current implementation inventory — unchanged, not release-ready
| Area | Existing tracked state / gap |
|---|---|
| Gateway | Authentication, jobs and outbox source exist. `app/api/routes/jobs.py` still allows eight formats, 25MiB setting, multiple languages. `app/jobs/service.py` still lacks strict attempt-aware state handling; reliable post-SENT cleanup outstanding |
| Transcriber/Renderer | RabbitMQ consumers, tests, Dockerfiles and Groq workers present; crash/retry and file-validation/terminal-replay testing outstanding |
| PostgreSQL | `devops/deployment/compose.yaml` unchanged; fresh-volume schema init SQL not yet mounted. Health check pg_isready is availability, not schema verification |
| RabbitMQ | Unchanged image `rabbitmq:4-alpine`; private read-only Management API/Nagios user not implemented |
| Email | Gateway SMTP supervisor present; Gmail integration and post-SENT cleanup not verified |
| Frontend | Scaffold and specifications; working UI/container not yet implemented |
| CI/CD | Jenkinsfile and Docker Hub immutable-tag publish pipeline not yet implemented |
| Terraform | **2026-12-02 update:** `versions.tf`, `providers.tf`, `variables.tf`, `main.tf`, `outputs.tf` now committed; no WSL `init/validate/plan/apply` run or VM provisioned by this session |
| Ansible | Specifications; no tested inventories/playbooks/roles or Vault integration |
| Nagios | Specifications; no tested checks/configuration, aggregate views or monitoring users |
| Legacy `services/docker-compose.yaml` | **Still tracked and incomplete**; deliberately untouched because it is collaborator implementation/config. Canonical deployment is solely `devops/deployment/compose.yaml`; retiring alternate requires owner-reviewed removal |
| Academic brief | Terraform selected while original assignment names Vagrant; explicit approval/extra deliverable pending. Frontend container required by assignment and missing |
## Safety and follow-up
- The only non-documentation root modification is `.gitignore`: ignore `*.tfvars` and `*.tfvars.json` to protect future Terraform credentials/overrides; existing sample `terraform.tfvars.example` remains tracked.
- `devops/deployment/.env.example` had only its copied-location comment updated after the rename; no secret values or runtime variable semantics changed.
- Do **not** treat this structural audit as proof that the pipeline works or that Terraform can apply. Run Python unit tests, Docker Compose config/health, live RabbitMQ/PostgreSQL/Gmail and manual resilience tests from [deployment/ACCEPTANCE.md](deployment/ACCEPTANCE.md) before release.
- Require contributor review before removing `services/docker-compose.yaml` or modifying their Python sources; use their local `SERVICE_SPEC.md` and `CORRECTIONS.md`.
## Navigation
[Root PRD](../PRD.md) · [DevOps overview](README.md) · [Terraform](infra/terraform/README.md) · [Ansible](infra/ansible/SPEC.md) · [Nagios](infra/monitoring/SPEC.md) · [Compose](deployment/compose.yaml) · [Event contract](deployment/EVENT_CONTRACT.md).
