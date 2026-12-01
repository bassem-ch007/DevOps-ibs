# Frontend — developer entry point

**Authoritative target behavior:** [SERVICE_SPEC.md](SERVICE_SPEC.md) · **Existing gaps:** [CORRECTIONS.md](CORRECTIONS.md). Current directory was a scaffold at the source audit; these documents do not claim implementation.

Frontend exposes cookie-auth login and English audio upload (.mp3/.wav/.m4a/.flac, max 24,000,000 B), render_type course/discussion, and owner-only job plus Gmail email-status views. Backend API is `https://api.lithoapp.online`; use `credentials: "include"` and the existing Origin/header CSRF approach. No Markdown preview/download; no direct RabbitMQ, Groq, DB, SMTP or secret access.

Cloudflare Workers/static hosting has been considered; **academic brief explicitly requires a containerized frontend**, so implement a Dockerfile/container or obtain instructor approval for equivalent hosting. Framework has not been fixed in approved decisions.

Coordinate API and shared-contract changes with Gateway; manual acceptance in [deployment/ACCEPTANCE.md](../devops/deployment/ACCEPTANCE.md).
