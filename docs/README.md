# Documentation map — DevOps-ibs / LithoApp

This index separates **implemented runtime behavior**, **deployment operations**, **service contracts**, and **historical design decisions**. Begin with the [repository overview](../README.md) and the [system architecture](architecture/README.md).

## Reading path

| Goal | Where to read | What it explains |
|---|---|---|
| Understand the product and the team split | [Root README](../README.md) and [PRD](../PRD.md) | User journey, ownership, approved MVP constraints |
| Understand network and services | [Architecture](architecture/README.md) | Frontend vs API, two Docker networks, Proxmox and Cloudflare boundaries |
| Trace a single audio job | [Runtime integration](architecture/INTEGRATION.md) | HTTP, PostgreSQL outbox, RabbitMQ, Groq workers, SMTP and cleanup |
| Learn DevOps responsibilities | [DevOps guide](../devops/README.md) | Terraform, Ansible, Docker Compose, GitHub Actions, Cloudflare, secrets |
| Operate the deployment | [Release runbook](operations/RELEASES.md) | Manual CI and CD, SHA-only images, latest discovery and rollback |
| Diagnose a failure | [Troubleshooting](operations/TROUBLESHOOTING.md) | CORS, SSH, Vault, Compose, image tags, broker and database |
| Integrate API clients | [HTTP API](api/README.md) | Endpoints, authentication, upload/status contract |
| Integrate workers | [RabbitMQ event contract](../devops/deployment/EVENT_CONTRACT.md) | Queue names, message fields, files and retry boundaries |
| Understand service internals | [Gateway](../services/gateway/README.md), [Transcriber](../services/transcriber/transcript_service/README.md), [Renderer](../services/renderer/README.md), [Frontend](../frontend/README.md) | Each module's responsibilities and code map |
| Understand VM provisioning | [Terraform](../devops/infra/terraform/README.md) | Proxmox template, VM 200, protected Terraform operations |

## How to read status claims

- **Implemented in the repository:** established by source files, not merely by a plan or diagram.
- **Verified in the deployed environment:** reports an observed check; e.g. Gateway health returned HTTP 200, Docker reported Gateway healthy, and the three production CORS origins passed preflight on 2026-12-03.
- **Documented design or academic target:** a specification/decision which is not necessarily enabled in the deployed environment.
- **Not deployed:** Jenkins jobs, Nagios server configuration and Vagrant automation are not present in the current repository. The Gateway monitoring command exists but does not establish a Nagios installation.

The approved [PRD](../PRD.md) records the original team agreement. When a dated design note conflicts with the current application or infrastructure, follow the **checked-in implementation and deployed configuration**; do not silently claim design-only features are live.

## Ownership and contribution

Service owners maintain their application code and local specifications. DevOps owns the shared Compose topology, Terraform, Ansible, release documentation and CI delivery. A schema or event change needs coordination across Gateway, both workers and UI clients. For documentation fixes, prefer relative links, verified commands, and explicit distinctions among manual CI, manual CD, and runtime orchestration.

All diagrams in these guides are Mermaid code blocks rendered by GitHub; they describe **logical** connections, not firewall rules or guaranteed real-time status.
