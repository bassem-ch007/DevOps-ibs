# Troubleshooting — deployed DevOps-ibs

Start from the component boundary: **browser → Cloudflare Worker frontend → browser's separate API call → Cloudflare Tunnel → Gateway → PostgreSQL / RabbitMQ → workers → Gmail**. Collect the failing HTTP status, container status, relevant service log and deployed SHA *before* changing anything.

## Fast read-only checks

On WSL use <code>ssh lenovo-remoteserver</code>; on Proxmox activate Ansible:

~~~bash
source /opt/devops-ibs/ansible-venv/bin/activate
cd /opt/devops-ibs/ansible
ansible app_servers -m ping
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose ps'
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose images'
curl -i https://api.lithoapp.online/health/ready
~~~

The <code>shell</code> module may print CHANGED for a read-only inspection; this does not mean containers were modified.

## Failures by layer

| Symptom | Likely boundary | Safe next check |
|---|---|---|
| <code>ansible: command not found</code> on WSL | Wrong machine | SSH to Proxmox, activate <code>/opt/devops-ibs/ansible-venv</code> |
| <code>Attempting to decrypt but no vault secrets found</code> | Vault option omitted | Supply <code>--vault-password-file .../ansible-vault.pass</code> even for <code>configure.yml --syntax-check</code> |
| SSH inventory unreachable | Proxmox → VM 200 | <code>ansible-inventory --graph</code>, <code>ansible app_servers -m ping</code>, check guest address and SSH key |
| Docker Hub latest lookup fails | Proxmox → Docker Hub tags API | Check network/API and full listing; deploy a known full SHA; do not invent a new SHA |
| Image pull fails | Docker Hub tag/auth/connectivity | Check exact namespace/service/SHA from successful CI run |
| Compose validation fails | VM config/interpolation | <code>docker compose --env-file .env config --quiet</code>; avoid printing full expanded config |
| Gateway container unhealthy | Gateway / PostgreSQL | Check Gateway logs, Postgres health and migration/schema state |
| API health 200 but login fails from browser | Origin/cookie/CSRF | DevTools Network, OPTIONS response, POST status, cookie settings |
| Queued job never progresses | Outbox / broker / transcriber | Verify RabbitMQ readiness, outbox pending metric, worker logs |
| Render completes but email not SENT | Gateway SMTP supervisor | Gateway logs, provider credentials, job <code>email_status</code> |
| Frontend deployed but calls wrong API | Vite build-time variable | Confirm <code>VITE_API_URL</code> was set to production API in frontend workflow |

## CORS: three accepted production origins

The production Gateway runtime environment should list all three:

~~~text
https://app.lithoapp.online
https://lithoapp.online
https://www.lithoapp.online
~~~

Test the preflight from any host with network access:

~~~bash
for origin in \
  https://app.lithoapp.online \
  https://lithoapp.online \
  https://www.lithoapp.online
do
  printf '%s: ' "$origin"
  curl -fsS -D - -o /dev/null \
    -X OPTIONS https://api.lithoapp.online/auth/login \
    -H "Origin: $origin" \
    -H "Access-Control-Request-Method: POST" \
    -H "Access-Control-Request-Headers: content-type,x-csrf-token" \
    | grep -i '^access-control-allow-origin:'
done
~~~

A preflight success does **not** mean an authenticated browser operation worked. The Gateway sets a Secure HttpOnly SameSite=Lax cookie on login and requires a trusted Origin plus the presence of <code>X-CSRF-Token</code> on mutations. A 403 may be from the CSRF/Origin middleware, not only from CORS. Check the browser's exact Origin and request headers; never set CORS wildcard with credentials.

## Broker, stage and email debugging

~~~bash
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose logs --tail=40 gateway'
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose logs --tail=40 transcriber renderer'

# Read-only aggregate counters without exposing users' recordings or emails:
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose exec -T gateway python -m app.monitoring'
~~~

The gateway stores <code>jobs</code> and <code>outbox_events</code> in PostgreSQL. Worker work is **asynchronous**: the Gateway publishes <code>audio.ready</code>, Transcriber emits <code>transcript.ready</code>, and Renderer emits <code>document.ready</code>. Failures may be retried and routed to DLQs. See the [event contract](../../devops/deployment/EVENT_CONTRACT.md); do not republish messages casually in production.

## Inspect PostgreSQL without exposing passwords

From Proxmox via Ansible, run <code>psql</code> inside the database container; credentials are already in its environment:

~~~bash
ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose exec -T postgres sh -c '"'"'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'"'"''

ansible app_servers -b -m shell \
  -a 'cd /opt/devops-ibs/runtime && docker compose exec -T postgres sh -c '"'"'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT COUNT(*) FROM jobs;"'"'"''
~~~

The application tables are <code>users</code>, <code>sessions</code>, <code>jobs</code>, <code>outbox_events</code> and <code>processed_events</code>; <code>alembic_version</code> is migration metadata. For a presentation, show counts and schema, not account emails, password hashes, JWTs or transcripts.

## Recovery boundaries

- <code>docker compose down -v</code> **destroys named persistent volumes**; do not use it for troubleshooting.
- A container restart does not perform SQL migration and does not necessarily clear a job stuck in application state.
- A Gateway-only SHA rollback restores image code, but does not reverse a database migration, sent email or external Groq request.
- A Cloudflare Tunnel connector exists outside the normal Compose stack in the current environment; check <code>docker logs --tail=40 devops-ibs-cloudflared-bootstrap</code> on VM 200 if public API traffic fails.
- The DSA deprecation warning from Ansible's Python dependencies is non-blocking when the play recap shows zero failures.

For the operator release sequence see [RELEASES.md](RELEASES.md). For component placement see [architecture](../architecture/README.md).
