# Nagios — corrections and implementation tasks
At static audit the monitoring folder is a placeholder, not running Nagios.
| ID | Work | Evidence |
|---|---|---|
| NG-01 | Create Nagios configurations and service check plugins for VM, Docker, Gateway, PostgreSQL, RabbitMQ | Nagios valid configuration / service view |
| NG-02 | Add PostgreSQL aggregate monitoring views (without new business tables) and dedicated read-only role | Permission tests deny raw table reads/writes |
| NG-03 | Enable RabbitMQ private management API and read-only user; no Internet-exposed UI | API 200 with authorized monitor; write/consume denied |
| NG-04 | Check backlog, 4 DLQs, outbox publishing age, stuck jobs, SMTP email attempts/errors | Synthetic fault → alert |
| NG-05 | Confirm /health/ready broker dependency doesn't block Q5 ingress while outages | Broker-off upload & Nagios alert |
| NG-06 | Add operator documented alert investigation and DLQ replay; don't automatically replay/mark FAIL | Runbook/manual validation |
| NG-07 | Don't retire Gateway's existing monitoring code until checks provide equivalent evidence | Comparative validation |
