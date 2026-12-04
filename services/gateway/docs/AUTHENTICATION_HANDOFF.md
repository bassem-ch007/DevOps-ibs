> **Implementation handoff, originally 2026-12-01.** The authentication API still runs inside the Gateway, but status statements below about deployment being pending are historical. On 2026-12-03 the Gateway was healthy on VM 200 and its API/CORS preflight responded correctly for app, root and www LithoApp domains. Browser login and cookie behavior should still be tested end to end. For **current deployment**, see [Gateway README](../README.md), [API guide](../../../docs/api/README.md) and [release runbook](../../../docs/operations/RELEASES.md).

# Gateway Authentication — Team Handoff

**Project:** DevOps-ibs  
**Component:** Gateway API  
**Status at original writing (2026-12-01):** MVP backend implementation completed; deployment and real-database integration verification were pending. See current-status note above.  
**Last updated:** 2026-12-01

This document describes the authentication functionality implemented in the Gateway, its security decisions, and the integration requirements for frontend and DevOps contributors.

The source code remains authoritative if this document and the implementation ever differ.

---

## 1. Scope and Design

The Gateway provides account registration, login, session validation, and logout for the DevOps-ibs web application.

Authentication is implemented centrally in the Gateway. The frontend does not manage passwords, create JWTs, or access the database directly.

### Implemented MVP functionality

- Public account registration.
- Email normalization and uniqueness enforcement.
- Optional user full name.
- Password hashing using Argon2 through `pwdlib`.
- Login using email and password.
- Signed JWT stored in a secure HTTP-only cookie.
- Persisted database sessions.
- Server-side session validation and revocation.
- Authenticated-user endpoint.
- Logout and cookie clearing.
- Trusted-origin and custom-header checks for mutations.
- CORS configured from application settings.

### Explicitly outside the MVP

The following features are not implemented:

- Email verification.
- Forgot-password or password-reset flow.
- Password-change endpoint.
- Account deletion.
- Admin dashboard or admin roles.
- Multi-factor authentication.
- Session/device management UI.
- Automatic login immediately after registration.

Registration creates an account but does not create a login session. The user must log in separately.

---

## 2. Architecture and Source Files

Authentication code is located in `app/auth/`, and the HTTP endpoints are in `app/api/routes/auth.py`.

| File | Responsibility |
|---|---|
| `app/auth/models.py` | SQLAlchemy `User` and `Session` models |
| `app/auth/schemas.py` | Request and response validation |
| `app/auth/security.py` | Password hashing, session-token hashing, JWT creation and decoding |
| `app/auth/service.py` | Registration, authentication, session creation, validation and revocation |
| `app/api/routes/auth.py` | HTTP endpoints and authentication dependency |
| `app/middleware/csrf.py` | Trusted-origin and custom-header checks |
| `app/middleware/cors.py` | CORS configuration |
| `app/config.py` | Authentication and browser-access settings |
| `app/db/` | Database session and base configuration |
| `migrations/versions/` | Database schema migrations |
| `tests/test_auth_api.py` | Authentication endpoint tests |
| `tests/test_auth_service.py` | Authentication service tests |
| `tests/test_auth_security.py` | Password and JWT security tests |

### Request flow

```text
Browser
   |
   | HTTPS request
   v
Cloudflare / API domain
   |
   v
Gateway middleware
   |
   +--> CORS policy
   |
   +--> Trusted Origin + X-CSRF-Token checks
   |
   v
Authentication route
   |
   v
Authentication service
   |
   +--> Password hashing / verification
   |
   +--> JWT creation / validation
   |
   v
PostgreSQL
   |
   +--> users
   |
   +--> sessions
```

The frontend communicates with the Gateway over HTTP APIs. It must not connect directly to PostgreSQL.

---

## 3. Database Model

### `users`

| Column | Description |
|---|---|
| `id` | UUID primary key |
| `email` | Unique normalized email address, maximum 320 characters |
| `full_name` | Optional name, maximum 120 characters |
| `password_hash` | Password hash; never plaintext |
| `is_active` | Account activation flag |
| `created_at` | Account creation timestamp |
| `updated_at` | Last update timestamp |

The email is normalized using `strip().lower()` before registration and authentication.

The database enforces uniqueness through the named constraint:

`uq_users_email`

This protects against concurrent registration attempts as well as ordinary duplicate submissions.

### `sessions`

| Column | Description |
|---|---|
| `id` | UUID session identifier |
| `user_id` | Foreign key to `users.id` |
| `token_hash` | SHA-256 digest of the JWT |
| `expires_at` | Session expiration timestamp |
| `revoked_at` | Revocation timestamp, nullable |
| `created_at` | Session creation timestamp |

The raw JWT is not stored in PostgreSQL.

A session is valid only if:

- The JWT signature and required claims are valid.
- The referenced user exists and is active.
- The session exists in the database.
- The stored token hash matches the presented JWT.
- The session has not been revoked.
- The session has not expired.

This database-backed check means logout can invalidate a session before the JWT's original expiration time.

---

## 4. API Contract

Base URL in the planned deployment:

`https://api.lithoapp.online`

All examples below use JSON unless otherwise specified.

### 4.1 Register

`POST /auth/register`

Creates a new account.

Example request:

```json
{
  "email": "user@example.com",
  "password": "a-long-and-correct-passphrase",
  "full_name": "Example User"
}
```

`full_name` is optional:

```json
{
  "email": "user@example.com",
  "password": "a-long-and-correct-passphrase"
}
```

Validation:

- Email must be a valid email address.
- Email whitespace is trimmed.
- Password length must be between 12 and 128 characters.
- Password whitespace is preserved; it is not silently trimmed.
- Optional full name is trimmed and must contain 1–120 characters when supplied.
- Email is stored in lowercase.

Successful response: `201 Created`

```json
{
  "id": "user-uuid",
  "email": "user@example.com",
  "is_active": true
}
```

The endpoint does not set an authentication cookie.

Possible errors:

| Status | Meaning |
|---|---|
| `201` | Account created |
| `409` | An account with this email already exists |
| `422` | Request validation failed |
| `403` | Origin or required CSRF header rejected |

### 4.2 Login

`POST /auth/login`

Example request:

```json
{
  "email": "user@example.com",
  "password": "a-long-and-correct-passphrase"
}
```

Email is trimmed and normalized for lookup. Password whitespace is preserved.

Successful response: `200 OK`

```json
{
  "id": "user-uuid",
  "email": "user@example.com",
  "is_active": true
}
```

The response also sets the `access_token` cookie.

Invalid credentials return:

`401 Unauthorized`

```json
{
  "detail": "Invalid email or password"
}
```

Unknown users, inactive users, and incorrect passwords use the same public error response.

### 4.3 Current User

`GET /auth/me`

Returns the identity associated with the current valid session.

Successful response: `200 OK`

```json
{
  "id": "user-uuid",
  "email": "user@example.com",
  "is_active": true
}
```

If the cookie is missing:

`401 Unauthorized`

```json
{
  "detail": "Authentication required"
}
```

An invalid, expired, revoked, or otherwise unusable session also returns `401`.

This endpoint is suitable for checking authentication when the frontend application starts or refreshes.

### 4.4 Logout

`POST /auth/logout`

Revokes the current database session when a valid session cookie is supplied and clears the cookie in the response.

Successful response:

`204 No Content`

The endpoint also returns `204` when no cookie is present, while still clearing the cookie.

---

## 5. Password and Token Security

### Password hashing

The implementation uses:

```python
password_hasher = PasswordHash.recommended()
```

Password hashes are generated and verified through `pwdlib`. The recommended configuration uses Argon2.

Important rules:

- Never store plaintext passwords.
- Never log passwords.
- Never return password hashes in API responses.
- Never send passwords through URLs or query parameters.
- Do not trim or otherwise silently modify passwords.

Registration enforces a 12-character minimum and a 128-character maximum. Login accepts 1–128 characters so existing credentials can be checked without applying registration-only minimum validation.

### JWT

The implementation signs JWTs with HS256.

Required claims:

| Claim | Purpose |
|---|---|
| `sub` | User UUID |
| `sid` | Database session UUID |
| `jti` | Unique token identifier |
| `iat` | Issued-at timestamp |
| `exp` | Expiration timestamp |

The JWT is signed using `JWT_SECRET_KEY`.

The decoder explicitly restricts accepted algorithms to HS256 and requires the listed claims.

### Session lifetime

The default session lifetime is seven days.

Configuration:

`SESSION_LIFETIME_DAYS`

Allowed range: 1–30 days.

The same configured lifetime is used for the persisted session expiration and cookie `Max-Age`.

### Cookie attributes

The login response sets:

| Attribute | Value |
|---|---|
| Name | `access_token` |
| `HttpOnly` | `true` |
| `Secure` | `true` |
| `SameSite` | `lax` |
| Path | `/` |
| Max-Age | Configured session lifetime |

The cookie is host-only because no `Domain` attribute is set.

The frontend must not attempt to read the cookie using JavaScript. The browser sends it automatically when the request is configured correctly.

HTTPS is required for the cookie to work in the intended deployment.

---

## 6. Frontend Integration Guide

The planned frontend origin is:

`https://app.lithoapp.online`

The API origin is:

`https://api.lithoapp.online`

### 6.1 API client requirements

Use a centralized HTTP client or shared Fetch wrapper.

Every request that needs authentication must include:

```typescript
credentials: "include"
```

For example:

```typescript
const response = await fetch(
  "https://api.lithoapp.online/auth/me",
  {
    method: "GET",
    credentials: "include",
  },
);
```

The browser manages the HTTP-only cookie. Do not store the JWT in:

- `localStorage`
- `sessionStorage`
- JavaScript-readable cookies
- Frontend application state

### 6.2 Mutation headers

All non-safe HTTP methods currently pass through the CSRF middleware.

The middleware requires:

- An `Origin` matching the configured allowed origins.
- An `X-CSRF-Token` header to be present.

For example:

```typescript
const response = await fetch(
  "https://api.lithoapp.online/auth/login",
  {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": "frontend-request",
    },
    body: JSON.stringify({
      email,
      password,
    }),
  },
);
```

The value shown is an example placeholder for the current implementation. The middleware currently checks header presence; it does not issue, store, or validate a synchronizer token or cryptographic CSRF token.

Do not interpret this as a complete token-based CSRF mechanism. Any future CSRF redesign must be agreed with the backend and reflected in the frontend contract.

### 6.3 Recommended frontend authentication flow

1. On application startup, call `GET /auth/me` with `credentials: "include"`.
2. If the response is `200`, consider the user authenticated.
3. If the response is `401`, show the login page.
4. On registration, call `POST /auth/register`.
5. After successful registration, direct the user to login; registration does not create a session.
6. On login, call `POST /auth/login`. The browser receives the cookie automatically.
7. After login, call `/auth/me` or update the authenticated application state from the successful response.
8. On logout, call `POST /auth/logout` with the required mutation headers.
9. Clear frontend authentication state and return to the login page.

### 6.4 Error handling

| Status | Frontend behavior |
|---|---|
| `401` | Treat the user as unauthenticated; redirect to login when appropriate |
| `403` | Display a safe origin/CSRF-related request error |
| `409` | Explain that the email is already registered |
| `422` | Display field-level validation errors |
| `5xx` | Show a generic temporary service error |

Never display stack traces, database errors, or internal server details to the user.

Do not assume that the registration endpoint automatically logs the user in.

---

## 7. DevOps and Deployment Requirements

### 7.1 Environment variables

The Gateway currently expects these settings:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `RABBITMQ_URL` | RabbitMQ connection string |
| `JWT_SECRET_KEY` | JWT signing secret; minimum 32 characters |
| `SESSION_LIFETIME_DAYS` | Session lifetime; default 7, range 1–30 |
| `ALLOWED_ORIGINS` | Comma-separated browser origins |
| `SMTP_HOST` | SMTP server host |
| `SMTP_PORT` | SMTP port; default 587 |
| `SMTP_USERNAME` | SMTP authentication username |
| `SMTP_PASSWORD` | SMTP authentication password |
| `SMTP_FROM_ADDRESS` | Sender address |

The default allowed origin is:

`https://app.lithoapp.online`

The application rejects an empty origin list and wildcard `*` origins.

`MAX_UPLOAD_BYTES` is a separate upload setting added for the next implementation phase; it is not part of authentication.

### 7.2 Secret management

DevOps must inject secrets through the deployment environment, Jenkins credentials, or Ansible Vault.

Do not commit:

- `JWT_SECRET_KEY`
- Database credentials
- RabbitMQ credentials
- SMTP credentials
- Production environment files containing secrets

The JWT secret must be stable across Gateway restarts and replicas that need to validate the same sessions. Rotating it invalidates tokens signed with the old secret.

### 7.3 HTTPS and Cloudflare

Expected routing:

```text
Browser
  |
  +--> https://app.lithoapp.online
  |       Frontend
  |
  +--> https://api.lithoapp.online
          Cloudflare Tunnel
               |
               v
          Gateway container
               |
               v
          PostgreSQL
```

Requirements:

- Serve the frontend and API over HTTPS.
- Preserve the API host and correct browser Origin.
- Do not expose PostgreSQL publicly.
- Do not expose RabbitMQ publicly.
- Keep the Gateway accessible through the intended tunnel/network path.
- Ensure the browser can send credentials and the required custom header.
- Keep CORS and CSRF allowed origins aligned with the actual frontend origin.

The frontend and API are different origins, so CORS must allow credentials and the configured frontend origin. They are expected to be same-site under the same registrable domain, but the cookie must still be sent using `credentials: "include"`.

### 7.4 Rate limiting

Cloudflare IP-based rate limiting is a DevOps responsibility.

At minimum, consider rate limits for:

- `POST /auth/login`
- `POST /auth/register`

Tune the limits using realistic application traffic. Avoid applying aggressive limits to ordinary `/auth/me` checks or future job-status polling.

The Gateway still validates credentials and sessions; edge rate limiting is an additional protection, not a replacement.

### 7.5 Database migrations

Gateway migrations are owned by the backend.

Current authentication-related schema history:

1. `d24cdd3e9504` — initial Gateway schema, including `users` and `sessions`.
2. `60b2e346bd0f` — adds optional `users.full_name`.

The initial migration also creates the job and messaging tables because they are part of the Gateway schema.

Deployment must apply migrations before starting an application version that depends on the new schema.

Do not assume migrations have been validated against the production database. Real PostgreSQL migration and upgrade verification remains part of integration/deployment validation.

---

## 8. Testing and Local Development

Run commands from:

`services/gateway/`

Activate the project's virtual environment first.

### Run authentication tests

```bash
pytest -q \
  tests/test_auth_api.py \
  tests/test_auth_service.py \
  tests/test_auth_security.py
```

### Run configuration and middleware tests

```bash
pytest -q \
  tests/test_config.py \
  tests/test_cors.py
```

### Run the complete Gateway test suite

```bash
pytest -q
```

### Run Ruff

```bash
ruff check .
```

### Existing test coverage

The current test suite includes coverage for:

- Password hashing and verification.
- Session-token hashing.
- JWT creation and decoding.
- JWT rejection with an incorrect secret.
- Timezone-aware token expiration.
- Successful and unsuccessful authentication.
- Unknown and inactive users.
- Session creation and persistence calls.
- Session validation and revocation.
- Registration normalization and password hashing.
- Registration without a full name.
- Login cookie attributes.
- Invalid login credentials.
- Authenticated-user endpoint behavior.
- Logout and cookie clearing.
- Missing and untrusted origins.
- Missing custom CSRF header.
- Duplicate email handling.
- Registration password validation.

Some route tests use mocked database sessions and service functions. Passing these tests does not, by itself, prove the complete flow against a real PostgreSQL instance.

The test suite may emit a Starlette deprecation warning about using `httpx` with `starlette.testclient`; this is a test dependency warning, not an authentication failure.

---

## 9. Current Implementation Status

| Item | Status |
|---|---|
| User and session SQLAlchemy models | Implemented |
| Registration service | Implemented |
| Login service | Implemented |
| Password hashing | Implemented |
| JWT creation and validation | Implemented |
| Persisted session validation | Implemented |
| Session revocation | Implemented |
| Register endpoint | Implemented |
| Login endpoint | Implemented |
| Current-user endpoint | Implemented |
| Logout endpoint | Implemented |
| Secure cookie attributes | Implemented |
| CORS configuration | Implemented |
| Trusted-origin/custom-header middleware | Implemented |
| Authentication unit/API tests | Implemented |
| Optional full-name migration | Implemented |
| Real PostgreSQL migration verification | Pending |
| Full HTTPS deployment verification | Pending |
| Production rate-limit tuning | DevOps pending |
| Browser end-to-end authentication test | Pending |
| Full token-based CSRF mechanism | Not implemented; current middleware checks header presence |

The backend authentication MVP is considered implemented. The pending items are integration, deployment, and hardening checks—not a reason to add out-of-scope authentication features now.

---

## 10. Important Rules for Future Contributors

1. Do not store or expose plaintext passwords or raw session tokens.
2. Do not put JWTs in browser local storage or session storage.
3. Do not remove the database-backed session check without an explicit security review.
4. Do not change cookie attributes without coordinating frontend and deployment changes.
5. Do not add a wildcard CORS origin.
6. Do not assume registration automatically authenticates the user.
7. Do not treat the current CSRF header-presence check as a validated CSRF token.
8. Do not add password reset, email verification, account deletion, or admin roles without revisiting MVP scope.
9. Keep authentication errors generic; do not expose whether an account exists during login.
10. Coordinate API contract changes with frontend and DevOps before merging.

### Useful references

- Authentication implementation: `app/auth/`
- Authentication routes: `app/api/routes/auth.py`
- Authentication tests: `tests/test_auth_api.py`, `tests/test_auth_service.py`, `tests/test_auth_security.py`
- Application settings: `app/config.py`
- CSRF middleware: `app/middleware/csrf.py`
- CORS middleware: `app/middleware/cors.py`
- Database migrations: `migrations/versions/`
- Gateway architecture: `ARCHITECTURE.md`

---

**Handoff note:** This document records the Gateway authentication implementation as inspected on 2026-12-01. Contributors should verify the current source and configuration before changing or deploying it.