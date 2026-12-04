# Gateway HTTP routes

The HTTP boundary is implemented under [routes/](routes/): [auth.py](routes/auth.py) owns register/login/me/logout and the authenticated-user dependency; [jobs.py](routes/jobs.py) owns audio submission and per-user status lookup.

Only Gateway has a public API. It returns **job and email state**, never the Markdown attachment. A browser uploads English audio under the 24,000,000-byte limit, with credentialed CORS and a trusted Origin plus <code>X-CSRF-Token</code> on mutations.

See [HTTP contract](../../../../docs/api/README.md), [Gateway README](../../README.md) and [OpenAPI JSON](../../openapi.json). PostgreSQL access is resolved through Gateway dependencies rather than exposed as a separate API.
