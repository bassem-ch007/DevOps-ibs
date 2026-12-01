# DevOps-ibs — manual functional and resilience acceptance plan
**Not executed.** Evidence owner records: timestamp, commit SHA, Docker Hub tag, machine, redacted commands/logs, expected versus actual, pass/fail, linked defect. Per Q31 this is NOT an automatic Jenkins gate; per Q32 it IS required before acceptance.
## Stage 1 — Startup and data
1. Bootstrap Ubuntu via Terraform+Ansible; verify Docker Compose services, health and one instance per app. Validate UID/workspace reads. Verify fresh PostgreSQL init script created five tables; note pg_isready alone is not schema verification.
2. Inspect RabbitMQ topic pipeline.events, direct pipeline.dlx, all four quorum stage queues and their four quorum DLQs; no PRECONDITION_FAILED across workers.
3. Validate existing JWT cookie auth, register/login/me/logout; origin/header CSRF as implemented; owner-only GET /jobs/{id}.
## Stage 2 — normal functionality
4. API uploads: four allowlisted types, English-only, signature/empty rejection, 24,000,000 pass and 24,000,001 HTTP 413, 202 job and outbox atomic commit; no extra business table.
5. End-to-end course and discussion with real Groq: transcript exists in /workspace/transcriber/<job>/transcript.txt; Renderer outputs /workspace/renderer/<job>/result.md with appropriate policy; statuses monotonic and error codes sanitized.
6. Real Gmail (controlled mailbox): attachment result.md, status SUCCEEDED/COMPLETED and independent email SENT after SMTP provider accepts, no preview/download endpoint, safe retryable cleanup of all per-job files, all DB records retained.
## Stage 3 — resiliency and security
7. Broker stopped before upload: Gateway through ingress still accepts HTTP 202, saves outbox; on recovery event publishes, no lost work.
8. Transcriber/Renderer restart after atomic output and confirmed publication but before ACK: replay reuses validated file, no unnecessary Groq call; duplicate input/outbox replays handled.
9. Force out-of-order worker job.status STARTED/SUCCEEDED/RETRY_PENDING/FAILED and document.ready; no same-stage false regression, no premature completed status, no terminal resurrection.
10. Transient failure: at most three worker/Gateway processing attempts with bounded backoff; RETRY_PENDING keeps PROCESSING stage. Permanent/expired: confirmed FAILED then DLQ. Malformed unidentifiable event DLQ directly.
11. Gmail temporary unavailable: retried without rerunning Groq; simulate accept-then-Gateway-crash pre-SENT, stale SENDING retry and possible duplicate; recovery does not cause loss.
12. Cleanup failure: after SENT commit, retry deletion without resending Gmail; simulate late broker redelivery after files removed; do not recreate completed job outputs.
13. Restart Gateway / RabbitMQ and verify reconnect, publisher confirmation/ACK, DLQ contents, operator recovery and shutdown. No sensitive data in logs.
14. Nagios: read-only SQL aggregate views/role, read-only RabbitMQ management user, queue/DLQ/outbox/stuck-job/SMTP/service alerts; no automatic stale-job restart; prove read-only privilege.
15. SHA Docker Hub image trace and rollback; Terraform/Ansible idempotence; VM capacity/CPU/RAM/storage adequate under workload.
## Blocking compliance questions
Academic PDF requires Vagrant even though approved infrastructure is Terraform; and requires containerized frontend although current plan targets Cloudflare Workers. Obtain documented instructor approval or provide the required deliverables before academic-compliance claim.
