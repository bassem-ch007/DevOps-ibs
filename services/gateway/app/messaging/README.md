# RabbitMQ event and outbox model

[models.py](models.py) contains the SQL outbox event for Gateway's initial <code>audio.ready</code> publication. The active publisher and the supervised <code>q.status</code>/<code>q.delivery</code> consumers are implemented in [app/pipeline.py](../pipeline.py), **not** in a separate RabbitMQ service container.

Gateway publishes metadata to <code>pipeline.events</code> and consumes worker events. Four durable quorum queues and corresponding DLQs are described in the [event contract](../../../../devops/deployment/EVENT_CONTRACT.md). The broker provides at-least-once event delivery; the Gateway persists business truth in PostgreSQL and uses <code>processed_events</code> to deduplicate deliveries.

See [architecture](../../../../docs/architecture/README.md) and [Gateway README](../../README.md).
