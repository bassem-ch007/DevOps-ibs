# Proxmox, Docker Compose, Terraform and Ansible
## Approved target
One Ubuntu VM under Lenovo Proxmox, initially one Gateway (single Uvicorn worker), one Transcriber (one job), one Renderer (one job), PostgreSQL, RabbitMQ; Cloudflare Tunnel optional, private Tailscale admin access when deployed. No scaling/extra app replicas. Existing container users preserved; integration tests determine whether volume permissions need repair.
## Terraform
Manage VM (cloud-init, CPU/RAM/disk/network/SSH/guest agent) through Proxmox API; run Terraform from outside target VM using Tailscale access. No tfstate/API tokens in Git; pin provider and reviewed plan. Current terraform directory is mainly documentation/example; .tf implementation gap.
## Ansible
Provision OS and Docker Engine/Compose, runtime networks and deployment, Vault encrypted app/SMTP/Groq/DB/broker/JWT secrets, restricted rendered secret files. Idempotent deploy and restart. No plaintext secrets in logs. Jenkins Credentials manages Docker Hub/GitHub/API CI secrets, triggers controlled Ansible deploy.
## Canonical Compose
Only deployment/compose.yaml. Retire services/docker-compose.yaml. Existing compose defines rabbitmq:4-alpine, postgres:17-alpine, edge+backend bridge, pipeline_work/postgres_data/rabbitmq_data, service_healthy dependencies. Need add fresh-DB init SQL mount (Q28), Gmail settings, app 24MB, Nagios management API access, and frontend compliance decision.
## Academic brief conflict — blocker
The provided original assignment explicitly requires **Vagrant plus Ansible or Bash** for VM provisioning. Q30 approves **Terraform** instead. These do not automatically satisfy the written requirement. Secure instructor approval for Terraform substitution **or** add a Vagrant-compatible deliverable; do not claim compliance until resolved. The brief also demands a frontend Docker image; current Cloudflare Workers-only frontend idea is insufficient without approval or a container deployment. The user explicitly selected Terraform, so do not silently replace it.
## Resource / readiness
Proxmox Lenovo host has limited RAM (~7.5GiB at prior inspection), so test VM and CI/Nagios resource footprint; no numeric SLA committed. Health probes: pg_isready for Postgres availability (not schema verification), broker diagnostics, Gateway /health/live,/health/ready. Do not claim integration works until live tests.
