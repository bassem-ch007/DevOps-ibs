# Frontend — DevOps-ibs web app

React 19 + Vite 8 single-page app: sign up / sign in, upload an English recording, follow the job live, receive the document by email. Design: *Neural Obsidian* (dark, indigo/cyan), Tailwind CSS v4 tokens in `src/index.css`, animations with Motion. Backend contract: [../../gateway/FRONTEND_REQ.md](../../gateway/FRONTEND_REQ.md).

**Status (2026-12-02):** complete and tested end to end in Docker with real Groq processing and a real Gmail delivery (course job and discussion job → `SENT`).

## How it talks to the backend

- The app always calls **`/api/...` on its own origin**. In development Vite's proxy forwards it to the gateway (`vite.config.js`); in Docker nginx does (`nginx.conf`). No CORS in between; the browser's `Origin` header is forwarded so the gateway's CSRF/Origin check still applies.
- **Session = JWT in the HttpOnly cookie `access_token`** set by `POST /auth/login`. JavaScript never reads or stores it; every request uses `credentials: 'include'`, and the app learns who is signed in from `GET /auth/me` (`src/auth/AuthContext.jsx`).
- Every POST sends `X-CSRF-Token` (`src/api/client.js`).
- Any 401 (expired / revoked session) clears the user and redirects to `/login?next=<page>` with a "session expired" notice; an explicit sign-out goes to the start page.
- Uploads use `XMLHttpRequest` for the progress bar, are checked first in the browser (`.mp3/.wav/.m4a/.flac`, non-empty, **at most 24,000,000 bytes** — the backend limit) and can be cancelled.
- Job pages poll `GET /jobs/{id}` every 3 s (backoff on errors, paused in hidden tabs, stop when final or after 15 min) — `src/hooks/useJobPolling.js`.
- The API has no job list: the browser keeps the user's recent job ids in `localStorage` (per user) for the "Recent recordings" list; unknown/foreign ids (404) are dropped.

## Screens

| Route | |
|---|---|
| `/` | landing page (signed-out) |
| `/register`, `/login` | forms with client validation, password strength, server errors per field |
| `/app` | drag-and-drop upload, course / discussion choice, progress, recent recordings with live status |
| `/jobs/:id` | animated 4-step tracker (queued → transcribing → writing → emailing), retry notice, final states (sent, email failed, processing failed with a friendly reason) |

## Run

**With Docker (whole stack)**, from the repository root:

```powershell
docker compose up -d --build
```

Open http://localhost:3000 (`FRONTEND_PORT`, default 3000). `http://localhost:3000` must be listed in `ALLOWED_ORIGINS` of `gateway/.env` (it is in `.env.example`).

**Development (hot reload)**, with the backend running in Docker:

```powershell
npm install
npm run dev
```

Open http://localhost:5173. `/api` is proxied to `GATEWAY_URL` (default `http://localhost:8000`, see `.env.example`).

Checks: `npm run lint`, `npm run build`.

## Configuration

| Variable | When | Default | Meaning |
|---|---|---|---|
| `VITE_API_URL` | build (Docker build arg) | `/api` | API base seen by the browser. Keep `/api` behind nginx; set e.g. `https://api.lithoapp.online` when the API is on another host (then that origin must allow the frontend in `ALLOWED_ORIGINS`). |
| `GATEWAY_URL` | `npm run dev` only | `http://localhost:8000` | where the Vite dev proxy forwards `/api` |

## Docker image

`Dockerfile`: Node 22 builds the app, `nginxinc/nginx-unprivileged` serves it on port 8080 (non-root). `nginx.conf`: SPA fallback, long cache for hashed assets, security headers, `/api/` → `http://gateway:8000/` (resolved through Docker DNS at request time, so the frontend starts even before the gateway), `client_max_body_size 25m` (the gateway enforces the exact 24,000,000-byte limit), `/healthz` for the container healthcheck.

## Code map

| Path | Role |
|---|---|
| `src/api/client.js` | fetch wrapper (cookies, CSRF header, error normalisation), XHR upload |
| `src/auth/AuthContext.jsx` | session state from `/auth/me`, login/register/logout, global 401 handling |
| `src/lib/jobs.js` | upload rules, job state → UI text, failure messages, recent jobs storage |
| `src/hooks/useJobPolling.js` | polling with backoff and visibility pause |
| `src/components/` | layout + route guards, UI kit (buttons, fields, pills, waveform), toasts |
| `src/pages/` | landing, auth, dashboard, job tracker, 404 |
| `nginx.conf`, `Dockerfile` | production serving |
