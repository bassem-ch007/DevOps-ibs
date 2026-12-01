# Transcriber (Python + Groq Whisper)

**Owner branch:** `backend`. Dedicated application container with its own Dockerfile and Python dependencies.

Consume `audio.ready` from `q.transcribe`, read `/workspace/gateway/<job_uuid>/`, transcribe with Groq, atomically save `/workspace/transcriber/<job_uuid>/transcript.txt` and publish `transcript.ready`. Track stage state and use manual ACK/retry/idempotency.

Compose currently expects `python -m app.consumer`. Update Compose together with DevOps if your package structure differs.
