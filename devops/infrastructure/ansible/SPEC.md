# Ansible — guest configuration and deployment specification
**Owner:** DevOps team. **Status:** approved target; playbooks/roles not yet implemented at audit. Related [CORRECTIONS.md](CORRECTIONS.md), [Terraform](../terraform/SPEC.md), [Deployment](../../deployment/SYSTEM_SPEC.md).
## Ownership and lifecycle
After Terraform provisioned one Ubuntu guest, Ansible reaches it over SSH/Tailscale and idempotently prepares OS, Docker Engine, Docker Compose plugin, service directories, firewall/private network settings, runtime secrets and optional Cloudflare Tunnel; Jenkins executes approved Docker Hub deployment through Ansible. **Do not recreate the VM** or manage business app algorithms in Ansible.
## Secrets
Ansible Vault encrypts deployment credentials: PostgreSQL, RabbitMQ (+ dedicated read-only monitoring user), Groq API, Gmail App Password, JWT secret and Cloudflare token as applicable. Jenkins Credentials handles pipeline/SSH/registry access; restrict any rendered env files to deployment account; no plaintext logged/committed. Use no_log for sensitive tasks.
## Deployment
Pull three immutable full-commit-SHA Docker Hub images (Gateway/Transcriber/Renderer) with same tag; populate canonical `devops/deployment/compose.yaml` variables and start stack; verify user permissions on pipeline_work *before* changing UIDs. Gateway one Uvicorn worker; workers concurrency one. Postgres fresh-volume approved init SQL, health availability then Gateway. No Alembic auto upgrade or create_all. RabbitMQ management configured privately for Nagios checks.
## Reliability
Repeated apply should be safe; no destructive recreation of Postgres/RabbitMQ volumes. Config backups/rollback behavior explicitly documented; app rollback uses known good SHA. Don't publish database or monitoring ports to Internet.
## Acceptance
Idempotent rerun, immutable SHA deployment, secret-redacted logs, Docker health/readiness and workspace permission check; real Groq/Gmail, recovery and Nagios tests performed manually under [deployment/ACCEPTANCE.md](../../deployment/ACCEPTANCE.md).
