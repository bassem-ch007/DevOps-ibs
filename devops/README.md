# DevOps implementation — what runs and who owns it

This is the operational entry point for the **implemented** DevOps-ibs / LithoApp deployment. It documents the repository as of 2026-12-04, rather than promising a future Jenkins or Kubernetes rollout.

## Components and boundaries

| Layer | Implementation | Responsibility | Where |
|---|---|---|---|
| Infrastructure as code | Terraform + bpg/proxmox provider | Define VM 200, cloud-init SSH user, compute, storage and network | [Terraform](infra/terraform/README.md) |
| Automation controller | Ansible in Python venv on Proxmox host | Provision guest, render secrets, deploy and maintain runtime | [Ansible](ansible/README.md) |
| Application host | Ubuntu VM 200 (devops-ibs-app) | Runs Docker and the backend stack | Proxmox / VM guest |
| Runtime orchestration | Docker Compose | PostgreSQL, RabbitMQ, Gateway, Transcriber, Renderer and optional tunnel connector | [Compose guide](deployment/README.md) |
| Backend build pipeline | GitHub Actions, manually dispatched | Test selected service(s), publish Docker Hub images tagged with full Git commit SHA | [Release runbook](../docs/operations/RELEASES.md) |
| Frontend build/deploy | GitHub Actions + Wrangler | Lint/build React-Vite SPA and publish assets to the existing Cloudflare Worker | [Frontend](../frontend/README.md) |
| Public entry | Cloudflare Worker and Cloudflare Tunnel | Serve frontend and carry API traffic privately to Gateway | [Architecture](../docs/architecture/README.md) |
| Network/private access | Proxmox networking + Tailscale + Docker bridge networks | SSH access to controller, internal container communications, edge boundary | [Architecture](../docs/architecture/README.md) |

**Not part of the current deployed toolchain:** a Jenkins release job, Nagios server/alert deployment, automated GitHub-to-VM CD, Kubernetes, and a separate email delivery service. A Gateway command exports aggregate metrics for possible Nagios integration, but no Nagios deployment is included here.

## Operator and runtime paths

~~~text
WSL terminal
  └── SSH alias lenovo-remoteserver (Tailscale)
        └── Proxmox lenovo-server
              ├── Terraform → Proxmox API :8006 → Ubuntu VM 200
              └── Ansible controller (/opt/devops-ibs/ansible)
                    └── SSH devops@192.168.1.18 (VM 200)
                          └── /opt/devops-ibs/runtime/
                                ├── compose.yaml
                                ├── .env (root:root, 0600; credentials)
                                └── db-init/01_gateway_schema.sql
~~~

Never copy runtime credentials to Git, paste Vault plaintext into logs, or print a fully interpolated Compose configuration in a presentation.

## Manual release lifecycle

~~~mermaid
flowchart LR
  A[Code merged to main] --> B[Manual backend GitHub Action]
  B --> C[Selected service tests]
  C -->|pass| D[Docker Hub image: full Git SHA]
  D --> E[Operator synchronizes Ansible files]
  E --> F[Manual Ansible deploy]
  F --> G[VM 200: Compose pull / targeted up]
  G --> H[Health, CORS and job checks]
  H -->|failure| I[Ansible redeploy previous SHA]
~~~

The workflow does **not** automatically run for a push. Backend CI only publishes immutable full-SHA tags, with no mutable Docker <code>:latest</code> tag. In Ansible, <code>image_tag=latest</code> is an **instruction to discover the newest published SHA** via Docker Hub's API. It is not an image tag passed to Docker. A deployment with <code>deploy_service=gateway</code> updates only Gateway and leaves the other services' pinned versions in place. See [Release runbook](../docs/operations/RELEASES.md).

## Infrastructure and runtime security

- Terraform authenticates to Proxmox with an API token and trusted TLS. Guest SSH is a separate key-based channel.
- Ansible reads encrypted <code>/opt/devops-ibs/secrets/vault.yml</code> using a local password file and writes a protected VM <code>.env</code>.
- Gateway is on **edge and backend** networks. Only the Gateway has PostgreSQL application credentials. Workers and PostgreSQL/RabbitMQ use **backend**; Cloudflare's tunnel connects through **edge**.
- Current public connector is a **standalone bootstrap cloudflared container**, manually joined to <code>devops-ibs_edge</code>. The Compose <code>public</code> profile is an *alternative*, not an additional connector to start indiscriminately.
- Cloudflare exposes <code>api.lithoapp.online</code> → <code>gateway:8000</code>. The Gateway container port is only exposed to its Docker networks; it is not published by Compose onto the VM host.
- Database and broker data are in separate persistent named volumes. The audio/transcript/Markdown workspace is shared among the three app containers and is cleaned after confirmed email acceptance.

## Where to go next

- [Ansible playbooks and roles](ansible/README.md) — provisioning, Vault, targeted SHA deployment, maintenance.
- [Docker Compose layout](deployment/README.md) — services, networks, volumes, bootstrap SQL.
- [Release procedure](../docs/operations/RELEASES.md) — operator steps and rollback.
- [Troubleshooting](../docs/operations/TROUBLESHOOTING.md) — safe diagnostics.
- [RabbitMQ event contract](deployment/EVENT_CONTRACT.md) — inter-service routing, retries and file paths.

## Constraints and future work

The Proxmox host is both Terraform and Ansible controller; do not describe it as a Kubernetes control plane. Terraform provisioning is separate from GitHub Actions deployment, and its <code>prevent_destroy</code> guard protects the VM from accidental destruction. The current backend has no automatic Alembic migration job or application-level automated rollback. Changes to an existing database schema require a deliberate migration plan. Vagrant and a deployable frontend Docker image are academic considerations recorded in the [approved PRD](../PRD.md), not current production deployment mechanisms.
