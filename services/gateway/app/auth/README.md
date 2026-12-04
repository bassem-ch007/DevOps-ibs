# Authentication package

[models.py](models.py) contains PostgreSQL-backed users and sessions; [schemas.py](schemas.py) validates requests/responses; [security.py](security.py) handles password hashing and JWT cryptography; [service.py](service.py) performs registration, login and session revocation.

The Gateway issues a **Secure HttpOnly SameSite=Lax** session cookie, stores only a digest of the JWT in PostgreSQL, and validates sessions server-side. Registration does not log users in. Browser mutations require a trusted Origin and the presence of an <code>X-CSRF-Token</code> header; this is **not** cryptographic CSRF token validation.

Routes are in [api/routes/auth.py](../api/routes/auth.py). See [authentication handoff](../../docs/AUTHENTICATION_HANDOFF.md), [Gateway README](../../README.md) and [frontend integration](../../../../frontend/README.md).
