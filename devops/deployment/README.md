# Docker Compose — production backend

Canonical runtime definition: [compose.yaml](compose.yaml). Project name: <code>devops-ibs</code>. This file is copied by Ansible from the Proxmox controller to VM 200 as <code>/opt/devops-ibs/runtime/compose.yaml</code>; the VM's protected <code>.env</code> supplies credentials and selected image versions.

## Services and ownership

| Service | Image | Networks | Reads / writes |
|---|---|---|---|
| <code>postgres</code> | <code>postgres:17-alpine</code> | backend | Persistent application database; accessed by Gateway |
| <code>rabbitmq</code> | <code>rabbitmq:4-alpine</code> | backend | Durable pipeline exchanges and queues |
| <code>gateway</code> | <code>bassem00/devops-ibs-gateway:&lt;SHA&gt;</code> | edge + backend | FastAPI, auth, jobs/outbox, status consumers, SMTP and cleanup |
| <code>transcriber</code> | <code>bassem00/devops-ibs-transcriber:&lt;SHA&gt;</code> | backend | Consumes <code>audio.ready</code>, calls Groq Whisper, writes transcript |
| <code>renderer</code> | <code>bassem00/devops-ibs-renderer:&lt;SHA&gt;</code> | backend | Consumes <code>transcript.ready</code>, calls Groq LLM, writes Markdown |
| <code>cloudflared</code> (optional) | <code>cloudflare/cloudflared:latest</code> | edge | Alternative Compose-managed tunnel connector, gated by profile <code>public</code> |

The deployed public tunnel currently uses a **standalone** bootstrap cloudflared container on the same edge network. It is not the above optional Compose service. The three Python applications are Gateway, Transcriber and Renderer; PostgreSQL and RabbitMQ are infrastructure, not additional application services.

## Docker networks

~~~mermaid
flowchart TB
  CF[Cloudflare Tunnel connector] --- E[edge: devops-ibs_edge]
  E --- G[Gateway :8000]
  G --- B[backend: devops-ibs_backend]
  B --- P[(PostgreSQL :5432)]
  B --- Q[(RabbitMQ :5672)]
  B --- T[Transcriber]
  B --- R[Renderer]
~~~

- **edge** is for Cloudflare-to-Gateway traffic; the tunnel does not need direct database or broker access.
- **backend** is for the Gateway, broker, database and worker processes.
- Gateway belongs to both networks, but does **not** function as a generic packet router.
- These are user-defined Docker bridge networks, not Proxmox bridges or VLANs. They reduce lateral reachability; they do not replace host security controls.

There is no host <code>ports:</code> publication for Gateway, PostgreSQL or RabbitMQ in the canonical Compose. Gateway's <code>expose: 8000</code> makes it addressable by peers on its Docker networks; Cloudflare Tunnel supplies public HTTPS. The Workers-based frontend does not live in this Compose stack.

## Persistent storage and exchanged data

| Volume / mount | Used by | Purpose |
|---|---|---|
| <code>postgres_data</code> | postgres | Database survives container recreation |
| <code>rabbitmq_data</code> | rabbitmq | Broker state survives container recreation |
| <code>pipeline_work:/workspace</code> | Gateway, Transcriber, Renderer | One job's staged audio, transcript, generated Markdown |
| <code>./db-init/01_gateway_schema.sql</code> | postgres (read-only) | Fresh-volume initial schema |

~~~text
/workspace/
├── gateway/<job_id>/source.m4a
├── transcriber/<job_id>/transcript.txt
└── renderer/<job_id>/result.md
~~~

RabbitMQ messages contain **metadata**, not audio or Markdown bytes. Gateway owns post-<code>SENT</code> file cleanup; PostgreSQL rows are retained.

### Database initialization versus migration

The SQL mount is executed by the official PostgreSQL entrypoint **only when the database data directory is first initialized**. Re-copying the SQL file or recreating a database container with its volume intact will *not* migrate an existing database. Alembic migration history is under [Gateway migrations](../../services/gateway/migrations/); the current Ansible deploy role does **not** run Alembic. An existing schema change needs a separately reviewed migration and backup plan.

## Image versions and targeted updates

~~~text
DOCKERHUB_NAMESPACE=bassem00
IMAGE_TAG=<legacy fallback SHA>
GATEWAY_IMAGE_TAG=<Gateway SHA>
TRANSCRIBER_IMAGE_TAG=<Transcriber SHA>
RENDERER_IMAGE_TAG=<Renderer SHA>
~~~

The app images accept independent version variables; when one is absent, Compose falls back to <code>IMAGE_TAG</code>. The CI pipeline publishes **only immutable full SHA tags** for a selected service. Ansible resolves its <code>image_tag=latest</code> command to a SHA before calling Docker. The optional Cloudflare image independently uses the upstream <code>cloudflare/cloudflared:latest</code> tag.

## Operational commands (on VM or via Ansible)

~~~bash
cd /opt/devops-ibs/runtime
sudo docker compose ps
sudo docker compose images
sudo docker compose logs --tail=50 gateway
sudo docker compose --env-file .env config --quiet
~~~

On the Proxmox controller, use [the Ansible inspection commands](../ansible/README.md). Do not run <code>docker compose config</code> without <code>--quiet</code> in a shared terminal: interpolation can reveal credentials. **Never run <code>docker compose down -v</code> on production:** the <code>-v</code> option deletes persistent PostgreSQL, broker and workspace volumes.

## Runtime health and limitations

- PostgreSQL's <code>pg_isready</code> validates service connectivity, **not** correctness of the schema.
- RabbitMQ's diagnostics health check validates broker availability.
- Gateway's health check calls <code>/health/ready</code>; the endpoint requires PostgreSQL, while RabbitMQ readiness is informational because the Gateway's outbox can queue work until broker recovery.
- Workers are expected to be running, but they have no HTTP health endpoint in Compose. "Running" is not equivalent to end-to-end successful transcription.
- Both workers run a single consumer with <code>WORKER_CONCURRENCY=1</code>. Gateway has one Uvicorn process so its background consumers/outbox are not duplicated.

The shared [event contract](EVENT_CONTRACT.md) owns message routing; [runtime integration](../../docs/architecture/INTEGRATION.md) owns the end-to-end diagram.
