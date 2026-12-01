# Monitoring — DevOps handoff

**Approved specification:** [SPEC.md](SPEC.md) · **Implementation corrections:** [CORRECTIONS.md](CORRECTIONS.md) · **Runtime/system integration:** [deployment/SYSTEM_SPEC.md](../../deployment/SYSTEM_SPEC.md).

**Status:** the detailed requirements are documented; actual Terraform/Ansible/Nagios implementation has not been validated. The following historical notes are retained for context.

---

# Monitoring (DevOps branch)

Academic requirement: Nagios. Monitor Proxmox/VM availability, CPU/RAM/disk, FastAPI readiness, PostgreSQL, RabbitMQ broker and queue backlog, transcriber/renderer stage progress, gateway SMTP failures, Jenkins and Cloudflare Tunnel. Keep structured logs minimal; never log audio, transcripts, passwords, JWT, Groq key or final Markdown.
