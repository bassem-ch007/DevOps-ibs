# DevOps-ibs

Audio-to-Markdown application with **SMTP-only delivery**, developed by three collaborators. This repository is a **shared monorepo**: `main` holds the common structure and integration contracts, while `feature/backend`, `frontend`, and `devops` are working branches.

## How it works

A user authenticates with email/password, uploads an existing audio file and selects a render type. The **gateway** validates and stages audio, RabbitMQ dispatches `audio.ready` to the **transcriber** (Groq Whisper), which produces `transcript.ready` for the **renderer** (Groq text LLM). The renderer writes Markdown and sends `document.ready`; the **gateway** emails the Markdown attachment to the user's registered address via an SMTP provider. The frontend displays job and email-delivery status **only**; no Markdown preview or download endpoint.

## Project structure

```text
DevOps-ibs/
├── frontend/                     # Cloudflare Workers-hosted web UI (frontend team)
├── services/
│   ├── gateway/                  # FastAPI: IAM, upload, jobs, RabbitMQ + SMTP
│   ├── transcriber/              # Python consumer: audio -> transcript
│   └── renderer/                 # Python consumer: transcript -> Markdown
├── shared/
│   └── contracts/                # API/event schemas agreed between teams
├── deployment/
│   ├── compose.yaml              # 3 application containers + infrastructure
│   ├── .env.example              # Sample variables, never actual secrets
│   └── README.md                 # Compose operations & integration contract
├── infrastructure/
│   ├── terraform/                # Proxmox Ubuntu VM provisioning
│   ├── ansible/                  # Guest configuration, Vault, Jenkins, Nagios
│   └── monitoring/               # Nagios definitions/config
├── docs/
│   ├── architecture/             # Runtime and event diagrams
│   └── api/                      # HTTP + event contract documentation
├── .github/
│   └── pull_request_template.md
├── .gitignore
└── README.md
```

Some infrastructure and frontend folders still contain placeholder README files; Gateway and workers contain Python source, Dockerfiles and tests. Shared contracts and merged code take precedence over old planning text.

## Branches / ownership

| Branch | Primary work | Scope |
| --- | --- | --- |
| `main` | Team integration baseline | Approved shared layout and merged releases |
| `feature/backend` | Backend collaborator(s) | `services/`, `shared/contracts/`, backend tests and Dockerfiles |
| `frontend` | Frontend collaborator(s) | `frontend/`, API client, UI and Workers configuration |
| `devops` | DevOps collaborator(s) | `deployment/`, `infrastructure/`, CI/CD, networking and monitoring |

**Workflow:** commit to your feature branch, fetch and merge/rebase `main` regularly, open a pull request into `main` for review. Do not force-push shared branches, overwrite other people's changes or commit credentials. Any shared contract or Compose change must be communicated before merging. Deployments should only run from reviewed `main` changes.

## Operations and handoff

- **Three app containers:** `gateway`, `transcriber`, `renderer`; `postgres`, `rabbitmq` and optional `cloudflared` are infrastructure services.
- **Exactly one shared application volume:** `pipeline_work`, mounted by the three app containers as `/workspace`. Each writes its own directory: `/workspace/gateway`, `/workspace/transcriber`, `/workspace/renderer`.
- **Only the gateway connects to PostgreSQL.** Transcriber and renderer report progress through RabbitMQ `job.status` events, and PostgreSQL/RabbitMQ retain separate internal state volumes.
- **Cloudflare Workers** serves frontend; **Cloudflare Tunnel** reaches the gateway; **Tailscale** is private administration.
- **Terraform** provisions one Ubuntu VM on Proxmox; **Ansible/Vault** configures it; **Jenkins** builds/tests/pushes to Docker Hub/deploys; **Compose** runs the app; **Nagios** monitors it. Replacing the academic brief's Vagrant requirement with Terraform still needs instructor approval.
- The `deployment/README.md` defines service dependencies and Compose settings; `shared/contracts/` defines event payloads and status reporting. The Gateway, Transcriber and Renderer implementations are merged, but deployment and end-to-end verification are still outstanding. DevOps automation and the frontend remain largely unimplemented.

**Start with:** [Full system architecture](SYSTEM_ARCHITECTURE.md) and [repository integration audit](INTEGRATION_AUDIT.md). The audit is the prioritized list of mismatches, unverified features and upcoming DevOps work.

**Canonical Compose:** `deployment/compose.yaml`. The incomplete `services/docker-compose.yaml` is a non-production developer draft; do not deploy with it.

**Notion PRD (historical, may be outdated):** https://app.notion.com/p/42850d342a3c8078bdcdcd9bb77efa23 — consult team decisions and resolve conflicting versions before implementation. Do not assume publication of this skeleton means the app works.
