# Validation against uploaded questions, academic brief and merged repository
**Assessment date 2026-12-02. Method:** static merged main source review, existing audit, uploaded `devops_questions(1).txt` (~9 sections), original two-page academic PDF, and explicit Q1–Q32 conversation approvals. No live containers, GitHub Actions/Jenkins, Proxmox, email or Nagios were exercised here. **Design approval does not equal implementation or verified acceptance.**
## Answer-status legend
**DECIDED** = Q1–Q32 explicitly answered, **EXISTING** = confirmed source behavior but unapproved product expansion, **OPEN** = original questionnaire asks but 32 decisions did not settle it, **CONFLICT** = contradicted by brief/current code, **PENDING TEST** = planned only.
## Original question inventory — no false completion
| Original section | Answered by approved decisions / code | Open or conflicting questions still requiring deliberate scope/owner decision |
|---|---|---|
| 1. Auth/account (12) | Existing login, JWT, DB sessions, logout, /auth/me, Argon2; Q23 preserve CSRF | Public registration vs admin, email verification, required name, password policy, reset/token, change/revoke, deletion, inactive accounts, roles, session listing/revoke. Existing registration route ≠ all these choices approved. |
| 2. Upload (14) | Q1/Q2/Q3/Q4/Q5: formats, limit, language, render type, 202 outbox; source streams chunks, checks header/empty, normalizes path and DB rollback | Max audio duration; full decode validation, SHA256, duplicate submissions, multiple files, cancel, abandoned/failed file retention beyond Q21. Q21 covers successful-email cleanup only. |
| 3. RabbitMQ (15) | Q5/Q8/Q9/Q13–Q17 cover exchanges, routing, durability, retries, DLQ, dupes, ordering, outage, publisher confirms, schema v1, processed_events | Exact backoff timings may be implementation defaults; live broker reconnection, schema-invalid messages and DLQs **PENDING TEST**. |
| 4. gRPC (12) | Current architecture is RabbitMQ with shared disk, not gRPC | Is gRPC academically required? No explicit Q1–Q32 approval for endpoints, protobuf, streaming, TLS/mTLS, auth/timeout. Scope remains OPEN; do not implement opportunistically. |
| 5. Jobs (11) | Q6/Q7/Q8/Q9/Q10/Q18: four statuses, four stages, owner access, error codes, Nagios stale alerts | Progress %, ETA, history browse endpoint and pagination, user-driven retry, frontend polling interval, SSE/WebSockets, cancel. Only GET /jobs/{id} is established. |
| 6. Email (11) | Q6/Q19–Q22: Gmail TLS, registered recipient, Markdown attachment, independent SMTP 3 retries, ambiguous duplicates, cleanup | Subject/body customization, account email change, notification on job failure. Existing subject text not a newly approved UX policy. |
| 7. Frontend (34) | Q1/Q2/Q3/Q4/Q6/Q23 plus existing API host and cookie flow; minimal upload + status + email UI required | Framework, SPA, styling/responsive/dark mode, registration/reset/profile screens, recent jobs/history filters/retry, drag/drop/progress, client/query/form libraries, detailed API error UX, polling interval. **Frontend itself absent**, and academic Docker image required. |
| 8. Security (12) | Q23/Q24/Q25, existing signature/path/headers/logging, Q32 manual failure/permission testing, Cloudflare rate limit assigned | Malware scan, restrictive mode, max request at edge, security headers, audit logs, request IDs, tracing, exact threat policies. Existing controls not comprehensive approval. |
| 9. DevOps (15) | Q11/Q12/Q26–Q32: Compose, SQL fresh bootstrap, Terraform, Ansible, Vault, Jenkins, Nagios, rollback intent | Backup/recovery RPO, RabbitMQ persistence backup, precise Cloudflare rules, frontend CI, DB zero-downtime migrations, complete rollback drill, metrics stack alternatives. **Vagrant requirement conflicts with Q30**. |
## Current code/deployment validation matrix
| Requirement | Current evidence | Status and action |
|---|---|---|
| Four audio formats / 24,000,000 B / English | Gateway jobs.py currently allows eight extensions, en/fr/ar/es/de; config default 25 MiB; worker en | **MISMATCH:** align Gateway and worker/config/UI. |
| Two render types course/discussion | Gateway route + worker schemas/policies | **STATIC MATCH**, test live. |
| RabbitMQ v1 payload with legacy fields | jobs.py adds file_path/language/input_type/output_type; workers consume core | **STATIC MATCH Q13**, preserve. |
| Four queues and four DLQs | pipeline.py and worker declarations | **STATIC MATCH**, test quorum bindings. |
| Terminal-safe state transitions | gateway/jobs/service.py rank>=current | **MISMATCH:** late same-stage failure can regress prior success; design Q8. |
| Outbox survives broker outage | outbox and publisher code | **STATIC IMPLEMENTATION**, failure test needed. |
| Gmail SMTP | Gateway SMTP supervisor configured by env; provider default not fixed | **CONFIGURATION REQUIRED** for smtp.gmail.com:587 + real test. |
| Cleanup after SENT | No validated retryable file cleanup loop in inspected Gateway | **MISSING**; implement and test terminal replay. |
| Fresh schema SQL bootstrap | compose postgres data volume + pg_isready; no initdb SQL mount | **MISSING**; create approved init script, no separate schema gate. |
| RabbitMQ direct management monitoring | rabbitmq:4-alpine; no management plugin/user | **MISSING**; private read-only access needed. |
| Five DB tables | Existing models/migrations | **STATIC MATCH**, schema needs fresh-volume initialization. |
| Existing auth unchanged | Gateway implementation | **PRESERVE**, document CSRF limitation. |
| Frontend | frontend/README.md skeleton | **MISSING**; academic frontend container also unmet. |
| One Compose | deployment/compose.yaml canonical; services/docker-compose.yaml still tracked | **MISMATCH**, retire alternate. |
| Terraform/Ansible/Jenkins/Nagios | skeleton documentation only in earlier audit | **MISSING** implementation. |
| Academic Vagrant | PDF explicitly requires Vagrant; Q30 selected Terraform | **CONFLICT** requires instructor signoff or Vagrant deliverable. |
| Jenkins unit/build mandatory | no Jenkinsfile inspected | **MISSING**, implement. |
| E2E / resilience evidence | no live E2E executed in audit | **NOT VERIFIED**, Q32 plan only. |
## Legacy documentation correction register
- Existing INTEGRATION_AUDIT.md predates decisions and recommends *automatic migration job* / *removing obsolete fields* / *dummy SMTP tests*. These are **superseded** by Q11+Q28, Q13 and Q19 respectively; don't blindly implement old recommendations.
- Existing Notion “Chatgpt PRD” describes Markdown download, DB-backed workers, and a separate delivery container. The approved plan rejects all three. Mark historical copy superseded; canonical PRD is root PRD.md.
- Academic PDF requires Vagrant plus containerized frontend; do not claim completed compliance with Terraform plus hosted-only frontend.
## Next verification step
Implement gaps in the code and infrastructure through reviewed commits, then run Q32 manual acceptance. Do not label this documentation-based source assessment as a runtime PASS.
