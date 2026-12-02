# DevOps — infrastructure, runtime deployment and delivery
**Team ownership:** DevOps. Read the root [PRD](../PRD.md) first and this folder's specifications. No application code is housed or modified under `devops/`.

**Full repository check:** [REPOSITORY_AUDIT.md](REPOSITORY_AUDIT.md) — tracked-tree verification, preserved collaborator files, remaining implementation blockers.

## Layout
```text
devops/
├── README.md
├── deployment/
│   ├── compose.yaml                 # ONLY canonical application stack
│   ├── .env.example                 # placeholder variables; no secrets
│   ├── README.md                    # deployment entry point
│   ├── SYSTEM_SPEC.md               # full expected runtime / communication
│   ├── EVENT_CONTRACT.md            # schema-v1 RabbitMQ wire contract
│   ├── CORRECTIONS.md               # implementation gaps
│   ├── CICD.md                      # Jenkins + Docker Hub + Ansible handoff
│   └── ACCEPTANCE.md                # manual end-to-end / resilience plan
└── infrastructure/
    ├── README.md
    ├── terraform/
    │   ├── README.md
    │   ├── SPEC.md
    │   ├── CORRECTIONS.md
    │   └── terraform.tfvars.example
    ├── ansible/
    │   ├── README.md
    │   ├── SPEC.md
    │   └── CORRECTIONS.md
    └── monitoring/
        ├── README.md
        ├── SPEC.md
        └── CORRECTIONS.md
```
## Strict responsibility boundary
- **Terraform:** Proxmox VM lifecycle from external admin workstation/Tailscale; provider pins, variables, state and outputs (initial .tf files committed, WSL validation/apply pending). Do not manage Docker app resources inside Terraform.
- **Ansible:** configure Ubuntu VM and Docker/Compose, Vault-protected secrets, Gateway/worker runtime, restricted monitoring credentials, deploy SHA-tagged images; idempotent.
- **Jenkins:** mandatory unit tests + three successful Docker image builds, push approved Git commit SHA tags to Docker Hub, trigger Ansible deployment and rollback. Full pipeline tests remain manual.
- **Compose:** only `devops/deployment/compose.yaml`; single Gateway/Transcriber/Renderer, PostgreSQL and RabbitMQ, optional cloudflared. Do not deploy `services/docker-compose.yaml` (legacy developer draft).
- **Nagios:** independently checks restricted SQL aggregate monitoring views and private RabbitMQ management API; alert on stuck jobs, no automatic recovery.
## Workflow
1. Ensure backend and frontend owners follow their `services/*/CORRECTIONS.md` and `frontend/CORRECTIONS.md`.
2. Complete [Terraform spec](infra/terraform/SPEC.md), then [Ansible spec](infra/ansible/SPEC.md); test VM resource fit before applying.
3. Complete [Compose corrections](deployment/CORRECTIONS.md), including fresh-volume PostgreSQL SQL initialization **without automatic migrations** and separate health readiness.
4. Complete [Jenkins delivery](deployment/CICD.md), [Nagios monitoring](infra/monitoring/SPEC.md).
5. Execute [manual acceptance](deployment/ACCEPTANCE.md) and log actual results before declaring release.
## Constraints
The original academic brief asks for Vagrant and a containerized frontend. Terraform replaces Vagrant by approved project choice but academic instructor approval is still **unconfirmed**. The frontend must deliver a Docker image or have a confirmed exception.
**Documentation status:** approved plan, not proof of completed provisioning, builds or successful runtime.
