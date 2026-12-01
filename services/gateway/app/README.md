# Gateway Python package scaffold

Backend team creates `main.py` with `app = FastAPI(...)`, plus `config.py`, `api/`, `auth/`, `jobs/`, `messaging/`, and `delivery/`. Use FastAPI lifespan to manage one supervised RabbitMQ consumer lifecycle and internal publish recovery. **No implementation is provided here**. Compose will not start successfully until the module and dependencies exist.
