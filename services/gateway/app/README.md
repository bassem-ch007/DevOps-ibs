# Gateway Python package

Implemented (2026-12-02). See [../README.md](../README.md) for the API, configuration and behaviour, and the code map there. Entry point: `app.main:app` (one Uvicorn worker; the FastAPI lifespan starts the RabbitMQ/outbox and SMTP/cleanup loops in `app/pipeline.py`).
