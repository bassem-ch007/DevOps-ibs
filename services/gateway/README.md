# Gateway (FastAPI)

**Owner branch:** `backend`. The only public backend.

Roles: login/session JWT cookie, user ownership, audio upload validation and staging, job state API, RabbitMQ `audio.ready` publisher, `document.ready` consumer, SMTP attachment delivery, cleanup. Gateway is **one app container**, including supervised background work. Implement reconnect and avoid blocking FastAPI event loop.

Compose expects `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1` and `GET /health/ready`. Coordinate with DevOps before changing the image's entrypoint. Write audio under `/workspace/gateway/<job_uuid>/`, read Markdown from `/workspace/renderer/<job_uuid>/`.

See `deployment/README.md` and `shared/contracts/README.md`. No file download endpoint.
