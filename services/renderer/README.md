# Renderer (Python + Groq LLM)

**Owner branch:** `backend`. Dedicated application container with separate LLM client, server-owned policy templates and validation rules.

Consume `transcript.ready` from `q.render`, read `/workspace/transcriber/<job_uuid>/transcript.txt`, apply allowlisted render policy, validate structured results, atomically write `/workspace/renderer/<job_uuid>/result.md` and publish `document.ready`. The gateway then sends the result by SMTP.

Compose currently expects `python -m app.consumer`. No SMTP, public HTTP API or user-provided privileged prompts here.
