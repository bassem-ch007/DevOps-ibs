# Product UX & frontend requirements
## User journey
1. User authenticates via existing FastAPI endpoints and HttpOnly JWT session cookie.
2. UI selects one existing audio file and render policy (course/discussion); English-only.
3. Client validates extension and 24,000,000-byte maximum; server is authoritative.
4. POST /jobs multipart audio and render_type, credentials included; display 202 job identifier.
5. Poll owner-only GET /jobs/{id} for status, stage, email_status and safe errors. Browser may close and resume from persisted job ID when supported by UI.
6. Gmail sends result.md; UI displays email status; no Markdown preview, local rendering or download link.
## Required views
Login (and existing registration route if exposed), authenticated upload, single job details/progress and email-delivery status, session-expired handling, loading and error states, responsive layout. Dashboard/history depends on available backend list endpoint (not currently established); no fabricated API contract. No percentage or ETA unless API supports it.
## Public/API hosting
Frontend target app.lithoapp.online; API api.lithoapp.online; credentials:'include', exact CORS allowed origin. Never store JWT in JavaScript/localStorage. No direct broker/DB/workers. Existing CSRF Origin/header scheme preserved per Q23; document security caveat.
## Academic requirement conflict
The academic PDF explicitly asks for **each frontend/backend/AI component to have a Dockerfile and container**. Existing frontend/README.md names Cloudflare Workers hosting, and frontend code was not implemented in the static audit. A deployed containerized frontend (e.g. static build served by Nginx) is a required deliverable or instructor-approved exception; no automatic decision on framework (React/Vite not yet approved). The three-image Q27 decision covers three Python *application* images, but academic frontend container is a separate unresolved deliverable, not a completed fourth image.
## Unanswered questionnaire items
Frontend framework/SPA, dark mode, visual design, responsive breakpoints, account registration/reset/profile settings, job history/list/filter endpoints, UI library/query/form stack, upload progress, drag/drop, mobile, API-error messages 401/403/413/422/500 and polling interval remain implementation design choices. Do not silently label them approved. No preview/download, English-only, Gmail and two policies ARE settled.
## Acceptance
Demonstrate browser login, authorized upload validation, visible status transitions and Gmail SENT/FAILED, 401 session expiry and cross-account 404/non-disclosure, on narrow/mobile screen; capture screenshots and command outputs during Q32 manual test.
