# Jenkins CI/CD, image provenance, secrets and baseline security
## Pipeline
Checkout approved main commit; execute each Python service's unit tests (mandatory); build Gateway, Transcriber, Renderer images from existing Dockerfiles (mandatory); only on success push to Docker Hub under immutable full Git commit-SHA tags; record exact same SHA for all three images; Ansible deploys canonical Compose using those tags. Rollback by redeploying previously published SHA. Integration, live Gmail, real Groq and chaos/resilience tests are *manual*, not CI gate (Q31).
## Secrets boundaries
Ansible Vault stores encrypted deployment secrets; Jenkins Credentials stores CI/CD secrets. Runtime Docker Compose receives generated restricted env/secret configuration; never commit secrets, .env, tfstate, Gmail App Password, JWT key or API tokens. Mask logs and avoid printing secrets. No additional proprietary secrets manager approved.
## Security baseline
Preserve existing auth/CSRF code under Q23; known limitation: Origin + header-presence checks are not a cryptographically bound CSRF token. Secure/HttpOnly cookies, restricted CORS and owner-only job API must be manually tested. Audio validated by extension and signature (not necessarily complete audio decode); malformed media may fail in Transcriber. Rate limiting assigned to Cloudflare edge, details remain implementation choices. Never expose RabbitMQ management, PostgreSQL, Nagios or Proxmox admin to public Internet.
## Needed implementation
Jenkinsfile missing in source audit; stable unit test commands, Docker Hub credentials, 3 SHA images, reviewed Terraform plan, Ansible deployment/rollback, canonical Compose validation and deployment smoke checks. Q31 only explicitly makes unit tests/builds mandatory; optional lint/security scans recommended but not claimed accepted.
## Nondecisions from uploaded questions
Password policy and recovery, role permissions, malware scanning, request ID/tracing, threat model, backups, deep auth changes, security headers and advanced auditing remain unanswered unless existing implementation already provides behavior. Describe current behavior faithfully rather than asserting new features.
