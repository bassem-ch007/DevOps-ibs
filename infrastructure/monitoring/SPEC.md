# Nagios — standalone monitoring architecture
**Owner:** DevOps. **Approved design, currently not implemented.** Related [CORRECTIONS.md](CORRECTIONS.md) and [deployment](../../deployment/SYSTEM_SPEC.md).
## Independent direct monitoring
Nagios uses dedicated PostgreSQL role `nagios_monitor` with SELECT access **only to aggregate monitoring views** for counts/ages of job states, stuck PROCESSING jobs, pending/oldest outbox publication, email PENDING/SENDING/FAILED and retry counts. No SELECT on raw user/session/job tables; no DB write. Monitoring is a read-only exception to Gateway-only business DB access.
RabbitMQ monitoring uses management HTTP API and dedicated read-only user on private network (non-public); track queue depth, unacknowledged deliveries, four DLQs and broker health. Current `rabbitmq:4-alpine` image has no management UI/API by default; DevOps must choose management-enabled image or enable plugin, without exposing external port.
## Other checks
VM host CPU/memory/disk, Docker container health/restarts, Gateway /health/live and /health/ready, PostgreSQL availability, broker reachability, Gateway outstanding email failures, SMTP issue counts, optional tunnel/Jenkins health. Thresholds for stuck job/outbox delays operator-configurable; no numeric limits explicitly approved. Don't log PII, transcript, email secrets.
## Alert policy
Notify operator when unhealthy; **no automatic stale-job restart, forced FAILED or DLQ message ACK/replay**. Operator investigates RabbitMQ+DB+logs and replays only with an established manual DLQ procedure. Keep existing Gateway monitoring code until equivalent standalone Nagios checks are validated.
## Acceptance
Verify read-only SQL permissions cannot access users/jobs raw data, cannot modify state; management read-only user cannot consume/ACK queues. Force queue backlog, DLQ arrival, old outbox/stuck job, SMTP error, broker/DB/VM down and observe alerts and recovery. Keep actual evidence.
