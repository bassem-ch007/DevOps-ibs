# RabbitMQ JSON examples

The four example files in this folder illustrate event envelopes and fields. **They are illustrative**, not enough by themselves to guarantee validated serialization, queue topology or retry behavior. The backend team should turn these into versioned, tested Pydantic/JSON Schema models.

- `audio.ready.json`: gateway → transcriber; includes `render_type` and validated filename.
- `transcript.ready.json`: transcriber → renderer; forwards render type.
- `document.ready.json`: renderer → gateway's SMTP consumer.
- `job.status.json`: worker → gateway so only gateway needs PostgreSQL access.

RabbitMQ exchange is `pipeline.events`; queues and bindings appear in [contract](../README.md). No user audio/transcript or Markdown goes in messages. Use small identifiers and disk files in `pipeline_work`.
