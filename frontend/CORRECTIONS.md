# Frontend — implementation corrections and scope
**Status:** not implemented in audited main beyond README/scaffold. The approved application behavior is in [SERVICE_SPEC.md](SERVICE_SPEC.md).
| Priority | Current observation | Required work | Evidence |
|---|---|---|---|
| P0 | No complete frontend app/API integration | Build working responsive authentication, audio upload, job status and independent email-status UI | Browser flow with Gateway |
| P0 | Existing README does not choose framework | Pick and document maintainable framework/build for team (not an already approved architectural choice) | Build and source structure |
| P0 | No validated frontend Docker artifact; Cloudflare Worker hosting planned | Academic brief requires frontend Dockerfile/container or instructor exception | Container build/run or approval |
| P0 | Gateway currently allows 8 formats/25MiB/5 languages | Client allowlist .mp3/.wav/.m4a/.flac, 24,000,000 B, English only; server still authoritative | Boundary/invalid input tests |
| P0 | Historic Notion PRD promised download/preview | **Do not implement** preview/download; email attachment only | No download UI/API usage |
| P1 | JWT cookie auth backend exists | Use credentials include, /auth/me for session recovery, trusted Origin and required CSRF header; never store JWT in JS | Auth/logout/unauthorized tests |
| P1 | Backend GET /jobs/{id} exists but no established list endpoint | Poll supported per-job API, display stages and email state; don't fabricate job history/list API | 202 → state progression |
| P1 | UI handling for 401/403/404/413/422 errors absent | Human-readable safe messages and retry of browser operations without duplicating successful submissions | Manual negative tests |
| P1 | Integration test evidence absent | Manual cross-account privacy, real Gmail status, mobile/browser restart | Q32 acceptance record |
## Interfaces to keep stable
Gateway only; `POST /jobs` multipart (audio,render_type), `GET /jobs/{id}`; no direct broker/backend DB. Coordinate any API change via service owners and shared contracts.
