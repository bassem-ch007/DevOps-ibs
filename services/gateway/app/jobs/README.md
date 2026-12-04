# Jobs, persistence and state machine

[jobs/models.py](models.py) defines the per-upload job row; [schemas.py](schemas.py) exposes status fields; [service.py](service.py) applies worker events monotonically and protects terminal state; [audio.py](audio.py) validates and normalizes accepted audio to <code>source.m4a</code> using ffmpeg.

Every upload creates **one job plus one initial outbox record in the same PostgreSQL transaction**. Workers publish statuses and document-ready metadata via RabbitMQ; they do not update the database. Event IDs are stored for deduplication. Database records remain after the Gmail attachment is accepted and the shared workspace is cleaned.

The migrations live in [../../migrations/](../../migrations/) and the fresh database bootstrap in [../../db/init/](../../db/init/). Ansible **does not** automatically apply Alembic upgrades to an existing DB. See [Gateway README](../../README.md) and [runtime sequence](../../../../docs/architecture/INTEGRATION.md).
