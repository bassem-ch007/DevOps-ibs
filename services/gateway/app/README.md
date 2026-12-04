# Gateway application package

This package implements the **running FastAPI Gateway**, not a mock skeleton. Gateway is the only application component that speaks to PostgreSQL and the only backend HTTP entry point.

| Module | Responsibility |
|---|---|
| [main.py](main.py) | FastAPI router, lifespan, health checks, middleware |
| [config.py](config.py) | Environment validation, allowed browser origins, SMTP/broker/DB settings |
| [api/](api/) | Authentication and job HTTP endpoints |
| [auth/](auth/) | User, session, JWT and password verification |
| [jobs/](jobs/) | Audio conversion, job state machine, SQL models |
| [messaging/](messaging/) | Outbox event database model |
| [pipeline.py](pipeline.py) | RabbitMQ publisher and consumers, SMTP supervisor, retries, cleanup |
| [monitoring.py](monitoring.py) | Aggregate read-only counters for operational inspection |
| [middleware/](middleware/) | CORS, trusted Origin and CSRF-header checks, size guard |

The Gateway runs one Uvicorn worker inside the [canonical Docker Compose stack](../../../devops/deployment/README.md). Its workers are supervised async tasks **within the Gateway container**, not separate deployment services. For HTTP and DB semantics see [Gateway README](../README.md); for the full flow see [runtime integration](../../../docs/architecture/INTEGRATION.md).
