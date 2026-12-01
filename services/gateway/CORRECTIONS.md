# Gateway — corrections against approved requirements
**Source audit:** merged main, static source inspection, 2026-12-02. This file lists **work still needed**, not changes already made. Read [SERVICE_SPEC.md](SERVICE_SPEC.md) for full target.
| ID | Existing source / observed mismatch | Required correction | Verification |
|---|---|---|---|
| GW-01 P0 | `app/api/routes/jobs.py` FORMATS includes eight (.mpeg/.mpga/.ogg/.webm) | Restrict to .mp3,.wav,.m4a,.flac; preserve signature logic for these | Unit allow/reject and integration upload tests |
| GW-02 P0 | `app/config.py` default MAX_UPLOAD_BYTES is 25*1024*1024 | Exactly 24,000,000 bytes everywhere, boundary 24,000,000 accepted/24,000,001 413 | Unit boundary + 413 |
| GW-03 P0 | `app/api/routes/jobs.py` accepts fr/ar/es/de | English-only form/API; keep `language=en` event key per existing payload | 422 non-en; worker en |
| GW-04 P0 | `app/jobs/service.py` rank>=current; old failure can overwrite success in same stage and document event unconditionally completes non-FAILED | Stage/attempt-aware monotonic transition rules, explicit same-stage success and terminal guards; no new DB table or event field | Reorder/late FAIL/duplicate tests |
| GW-05 P0 | `app/pipeline.py` after email SENT has no complete file cleanup loop | Per-job safe cleanup only after SENT DB commit; idempotent retries, no SMTP resend on cleanup failure | Files removed, DB preserved, crash during delete |
| GW-06 P0 | `app/pipeline.py` gateway receive retry increments `data["attempt"]` and republishes same `event_id` | Clarify transport vs worker attempt without changing v1 fields; ensure attempt-aware status handling and dedup are coherent | Retry/out-of-order tests |
| GW-07 P1 | `app/pipeline.py` `document.ready` path existence check may race status; `consume_document` can accept it too early | Validate completed artifact and coherent rendering success without losing reordered legitimate message; avoid duplicate Gmail/reprocessing | Forced reordered message test |
| GW-08 P1 | `app/main.py` /health/ready requires RabbitMQ, Compose/Cloudflare depends on Gateway healthy | Keep API submission possible during temporary RabbitMQ outage, clarify liveness vs dependency readiness and tunnel behavior | Broker down: upload still HTTP 202 through ingress |
| GW-09 P1 | Gateway SMTP is provider-generic; no guaranteed Gmail config | DevOps inject smtp.gmail.com:587 STARTTLS and dedicated App Password; no hardcoded creds | Real Gmail controlled test |
| GW-10 P1 | Existing docs contradict newer decisions; `services/gateway/GATEWAY_IMPLEMENTATION.md` is historical code-level doc | Make SERVICE_SPEC authoritative; keep existing auth implementation, avoid unrelated auth rewrite. Update stale claims only | Reviewer checks spec, route behaviors |
| GW-11 P1 | Gateway currently lacks manual tested broker/outbox restart and DLQ replay procedures | Test reconnect, duplicate publish, ACK/requeue and document operator DLQ handling under deployment | Q32 manual evidence |
| GW-12 accepted risk | `app/middleware/csrf.py` checks Origin and x-csrf-token *presence*, not value | **Do not change** for MVP (explicit Q23), document limitation and test existing protections | Origin/header cases |
| GW-13 accepted contract | audio.ready contains file_path,language,input_type,output_type | **Keep existing keys** (explicit Q13); workers ignore extra fields; do NOT remove | Cross-service v1 compatibility test |
| GW-14 P1 | Current `/auth/register` exists, but full account lifecycle not specified | Preserve behavior; don't invent reset, verification, roles, email change | Regression auth tests |
## Dependency handoff
DevOps owns fresh schema SQL init mount, Compose, Gmail secrets, health probing, monitoring. Workers own their idempotent file reuse and event publishing. Gateway is sole application DB client; Nagios read-only aggregate view exception.
