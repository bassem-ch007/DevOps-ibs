# DevOps-ibs — audio transcription, Markdown generation and Gmail delivery

**Current state:** the architectural requirements are approved; implementation integration, frontend and DevOps deployment are still being completed. Start at [PRD.md](PRD.md) for the product and system contract. **Each team's detailed requirements are next to its implementation.** Do not implement from superseded older Notion drafts or historical README examples.

## Team working locations
| Working area | Description / contract | Code corrections |
|---|---|---|
| [Gateway](services/gateway/SERVICE_SPEC.md) | Auth, upload, jobs, outbox, RabbitMQ consumers, Gmail and cleanup | [Corrections](services/gateway/CORRECTIONS.md) |
| [Transcriber](services/transcriber/SERVICE_SPEC.md) | English Groq Whisper, audio.ready → transcript.ready | [Corrections](services/transcriber/CORRECTIONS.md) |
| [Renderer](services/renderer/SERVICE_SPEC.md) | Groq text LLM, transcript.ready → document.ready | [Corrections](services/renderer/CORRECTIONS.md) |
| [Frontend](frontend/SERVICE_SPEC.md) | Cookie login, upload, job+email status | [Corrections](frontend/CORRECTIONS.md) |
| [Deployment](devops/deployment/SYSTEM_SPEC.md) | Single Compose, PostgreSQL, RabbitMQ, SMTP/Cloudflare, shared file volume | [Corrections](devops/deployment/CORRECTIONS.md) |
| [Terraform](devops/infra/terraform/SPEC.md) | Proxmox Ubuntu VM provisioning | [Corrections](devops/infra/terraform/CORRECTIONS.md) |
| [Ansible](devops/infra/ansible/SPEC.md) | Guest config, Docker and Vault | [Corrections](devops/infra/ansible/CORRECTIONS.md) |
| [Nagios](devops/infra/monitoring/SPEC.md) | Read-only monitoring, alerts | [Corrections](devops/infra/monitoring/CORRECTIONS.md) |

**Repository change audit:** [DevOps structure and code-preservation report](devops/REPOSITORY_AUDIT.md).

**CI/CD:** [Jenkins and Docker Hub](devops/deployment/CICD.md) · **Manual acceptance:** [Deployment tests](devops/deployment/ACCEPTANCE.md) · **Wire contracts:** [Shared contracts](devops/deployment/EVENT_CONTRACT.md).

## Quick technical summary
1. Frontend on `app.lithoapp.online` authenticates with Gateway `api.lithoapp.online` (JWT Secure HttpOnly cookie), submits a single English .mp3/.wav/.m4a/.flac file ≤24,000,000 bytes, chooses course or discussion; Gateway responds 202 and maintains job status.
2. Gateway transactionally stores job+outbox in PostgreSQL then sends `audio.ready` to RabbitMQ. Transcriber writes `transcript.txt`; Renderer writes `result.md`, using one shared Docker volume and schema-v1 events.
3. Gateway internal worker tracks `job.status` and `document.ready`, sends Gmail SMTP attachment, records provider acceptance and then cleans job files. No preview/download. Database rows kept. Three processing attempts, durable quorum queues and four DLQs, at-least-once and terminal protections.
4. Exactly three application Python containers, plus PostgreSQL, RabbitMQ and optional Cloudflare Tunnel. Canonical [deployment/compose.yaml](devops/deployment/compose.yaml); `services/docker-compose.yaml` is retired and should not be used.
5. DevOps: Terraform Proxmox VM, Ansible Vault, Jenkins unit tests/build→Docker Hub immutable SHA images→Ansible deploy, Nagios. Manual end-to-end and resilience tests are required before signoff.

## Collaboration
Use feature branches (`feature/backend`, `frontend`, `devops`) and PRs to main; preserve work from other collaborators, especially existing authentication and renderer/transcriber implementations. Service owners coordinate changes to devops/deployment/EVENT_CONTRACT.md and devops/deployment/compose.yaml. Secrets, tfstate and env credentials never belong in Git.

**Academic deviation:** Vagrant is named by the original assignment but Q30 selects Terraform; instructor approval or supplemental Vagrant evidence is still needed. A frontend Docker image is also academically required; the current Cloudflare-hosted frontend-only plan is not automatically sufficient.

**Notion:** [Approved PRD](https://app.notion.com/p/42950d342a3c817fa3cfc22576debb6c). **Status:** documentation does not prove that code is already fixed or E2E validated.
