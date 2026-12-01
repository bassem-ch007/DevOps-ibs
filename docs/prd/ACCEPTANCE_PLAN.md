# Manual acceptance and validation evidence — Q32
**Status:** Plan, NOT execution report. Owner executes against deployment; capture timestamp, host, commit SHA, commands/output/screenshot, expected/actual, pass/fail and defect.
## Baseline
1. Create fresh VM using Terraform; apply Ansible Vault configuration; install Docker and deploy approved SHA images with deployment/compose.yaml. Confirm three app containers, PostgreSQL, RabbitMQ, Gateway readiness and optional tunnel. Fresh PostgreSQL initializes five tables through configured init SQL; note pg_isready alone does not validate schema.
2. Frontend available, authenticated via existing cookie; upload English .mp3/.wav/.m4a/.flac; verify >24,000,000 bytes returns 413, bad signature/extension 422; invalid file produces no committed job/outbox.
3. Valid course and discussion jobs: HTTP 202, DB job+outbox, RabbitMQ audio.ready, transcript.txt and result.md, job.status ordering, document.ready, Gmail accepts result.md as registered-user attachment, email SENT, and safe cleanup of all three filesystem stages. Verify five DB table records retained.
4. User A cannot access user B's job; expired session rejects; existing CSRF Origin/header checks tested without expanding scope.
## Fault injection
5. Stop RabbitMQ before submission: Gateway still responds 202 and stores outbox; restore broker; outbox publishes eventually with one logical job.
6. Crash Transcriber after confirmed transcript.ready but before ACK: redelivery reuses validated transcript and republishes without unnecessary extra Groq work.
7. Crash Renderer similarly: validated result reused. Reorder/duplicate job.status and document.ready: Gateway never regresses terminal success or overwrites later-stage state with stale failure.
8. Force transient worker API error: RETRY_PENDING, three total attempts maximum, bounded delay; eventual success clears error_code.
9. Force permanent worker error: confirmed FAILED event before DLQ; malformed event without usable job identity DLQ directly.
10. Break Gateway RabbitMQ consumer connection then restore; publishers/consumers reconnect and replay safely; status/doc events remain idempotent.
11. Fail Gmail SMTP temporarily; retries do not redo Groq. Simulate Gmail acceptance then crash pre-SENT: stale SENDING retries; accept possible duplicate; cleanup only when SENT commit confirmed.
12. Simulate cleanup failure and restart: safe eventual cleanup, no email resending; late replay cannot recreate already-cleaned successful job output.
13. Nagios: actual independent SQL read-only view counts, RabbitMQ management checks, DLQ, stuck-job, outbox, SMTP and infrastructure alerts; verify alert/resolution and that Nagios cannot modify DB/broker jobs.
14. Validate Docker Hub SHA version deployment/rollback, canonical Compose only and file permission boundaries.
## Sign-off conditions
No pass without observed evidence. Every failure scenario must be reproduced or explicitly marked NOT TESTED. Capture approved commit, exact image tags and secret-redacted logs. Resolve academic Vagrant and containerized frontend deviation before claiming compliance with assignment.
