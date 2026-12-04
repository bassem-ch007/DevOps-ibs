> **Scope note (2026-12-04):** Approved renderer policy/acceptance targets. Refer to [worker README](README.md), [shared wire contract](../../devops/deployment/EVENT_CONTRACT.md) and [release runbook](../../docs/operations/RELEASES.md) for the implemented deployment. A design target is not automatically evidence of passing runtime tests.

# Renderer — authoritative service specification
**Approved target, not automatically implemented.** Code `app/`, policies `app/policies.py`, RabbitMQ consumer `app/consumer.py`, Dockerfile in this directory. Read [CORRECTIONS.md](CORRECTIONS.md), [Gateway](../gateway/SERVICE_SPEC.md), [Transcriber](../transcriber/SERVICE_SPEC.md).
## Purpose
Convert an existing English transcript from Groq Whisper to structured English Markdown using existing Groq LLM/LangChain agent (configured `openai/gpt-oss-120b`) and server-owned `course` or `discussion` policies. Publish `document.ready` and `job.status` through RabbitMQ. No SQL, JWT, public HTTP, file download, SMTP or prompt supplied by user.
## Inputs
Consume `transcript.ready` on topic exchange `pipeline.events`, queue `q.render`, quorum/durable, one in-flight message (prefetch 1). JSON fields common `event_id,event_type,job_id,schema_version=1,attempt>=1,created_at`, plus `render_type=course|discussion`. Input file determined ONLY from job ID at `/workspace/transcriber/<job_id>/transcript.txt`; no paths or raw text in events. Invalid event without usable job identity → q.render.dlq.
## Processing and output
1. Validate v1 message, safe path and transcript existence/nonempty/length within renderer configured `MAX_TRANSCRIPT_CHARS` (currently 100000).
2. Publish `job.status` `stage=RENDERING,status=STARTED`.
3. If a previously complete, validated `/workspace/renderer/<job_id>/result.md` exists, reuse it; else apply existing `course`/ `discussion` policy, invoke Groq via current agent, validate output, write Markdown atomically.
4. Publish `document.ready` to `q.delivery` (envelope only; new event_id). Publish `job.status SUCCEEDED` (fresh event_id). ACK only after required confirmed publications.
5. Retry temporary error: `RETRY_PENDING` with safe code, bounded delay and attempt+1 copy to `q.render`, confirmed before input ACK; up to 3 total attempts. Permanent or exhausted: confirmed `FAILED` status then reject to `q.render.dlq`. Status publish failure → NACK/requeue original.
## Policies
Maintain established behavior in `app/policies.py`; `course` gives lecture/course study notes and revision aids; `discussion` gives discussion/meeting summary, decisions and action items only supported by transcript (do not hallucinate owners/deadlines). Output is English Markdown `result.md` only. Exact internal prompts/LLM schema remain renderer-owned, not client-selected.
## Messaging, state and email handoff
`document.ready` is an *event*, not a Gmail request carrying bytes. Gateway consumes q.delivery and q.status, validates existing result file, updates its 5-table PostgreSQL state, sends Gmail in its *own internal email supervisor*, persists `email_status`, then deletes per-job files only after SENT commit. Renderer must never send email or access user data. Both independent status and document events may reorder; Gateway handles safely. Preserve v1 common envelope and existing statuses and payload shape.
## Reliability, security, runtime
Exchange pipeline.events topic, DLX pipeline.dlx direct, four quorum main queues and DLQs shared across services, x-delivery-limit=2. Publisher confirms, persistent messages, at-least-once, strict idempotency, validated file reuse and safe paths. Do not regenerate files on late redelivery after email cleanup; coordinate terminal replay safeguard. One runtime container, existing UID1000, shared pipeline_work volume; safe logs without transcript/Markdown or keys.
## Acceptance
Unit tests for both policies, malformed transcript, length limits, agent failures, retries/final status, prefetch/queue equivalence, file reuse, replay and writing. Manual E2E confirms Gateway eventually records SUCCEEDED/COMPLETED, Gmail SENT, cleanup and out-of-order protections. See [release acceptance guidance](../../docs/operations/RELEASES.md).
## Not approved
New render types, non-English results, direct frontend downloads, independent email worker, gRPC or database connections.
