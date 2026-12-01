# Renderer — code and contributor starting point

**Authoritative approved specification:** [SERVICE_SPEC.md](SERVICE_SPEC.md) · **Current implementation corrections:** [CORRECTIONS.md](CORRECTIONS.md). Historical guidance describing direct SMTP from a delivery consumer, immediate completion sequencing, or changing Gateway to UID1000 is superseded.

Code lives at `app/`; runtime entrypoint is `python -m app.consumer`. The Renderer is a RabbitMQ worker (no public HTTP or business DB access).

- Consume `transcript.ready` from `q.render` with render_type `course` or `discussion`; read `/workspace/transcriber/<job_id>/transcript.txt`.
- Existing LangChain/Groq text agent renders English Markdown using server-owned policies; write `/workspace/renderer/<job_id>/result.md` atomically.
- Publish `document.ready` to `q.delivery` and `job.status` (RENDERING) to `q.status`, using topic exchange pipeline.events and schema v1.
- Three attempts with bounded backoff and confirmed FAILED before DLQ for attributable jobs. Existing runtime UID1000 retained.
- Gateway is solely responsible for job DB updates, Gmail SMTP and file cleanup after email SENT commit. Renderer must not send mail or expose user-facing document downloads.

Use [shared contracts](../../devops/deployment/EVENT_CONTRACT.md), [Gateway spec](../gateway/SERVICE_SPEC.md), [Transcriber spec](../transcriber/SERVICE_SPEC.md), and [deployment manual acceptance](../../devops/deployment/ACCEPTANCE.md) for cross-service tests.
