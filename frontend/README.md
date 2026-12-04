# Frontend — React SPA published to Cloudflare Workers

The frontend is a **React 19 + Vite 8 single-page application** styled with Tailwind CSS v4. It handles account registration/login, audio uploads, job progress and email-status feedback; backend processing and credential validation are owned by [FastAPI Gateway](../services/gateway/README.md).

## Current production deployment

~~~mermaid
flowchart LR
  B[Browser] -->|GET SPA assets| C[Cloudflare Worker: lithoapp-frontend]
  B -->|HTTPS fetch/XHR + cookies| API[api.lithoapp.online]
  API --> T[Cloudflare Tunnel]
  T --> G[FastAPI Gateway on VM 200]
~~~

The frontend is deployed using [.github/workflows/deploy-frontend.yml](../.github/workflows/deploy-frontend.yml), a **manual** GitHub Actions workflow:

1. Confirm GitHub variable <code>VITE_API_URL=https://api.lithoapp.online</code>, Worker name <code>lithoapp-frontend</code> and Cloudflare credentials.
2. Set up Node 22 and execute <code>npm ci</code>, <code>npm run lint</code>, <code>npm run build</code>.
3. Deploy the built static assets with Wrangler v4 to the **existing** Cloudflare Worker.
4. Perform an HTTPS smoke request to <code>https://app.lithoapp.online/</code>.

The Worker configuration is in [wrangler.jsonc](wrangler.jsonc): assets from <code>./dist</code>, SPA not-found fallback, <code>workers_dev=false</code>. Cloudflare custom domains are configured externally; they are not created by this workflow. The root domain and <code>www</code> are also configured for the frontend. There is **no current frontend Dockerfile/nginx service in the canonical production Compose**. Historical references to a Docker frontend represent an older local design, not the current deployment.

## Browser-to-Gateway contract

- Production client uses <code>VITE_API_URL=https://api.lithoapp.online</code>; [src/api/client.js](src/api/client.js) defaults to <code>/api</code> when no build-time URL is supplied.
- Session is stored in a <code>Secure</code>, <code>HttpOnly</code>, <code>SameSite=Lax</code> cookie named <code>access_token</code>, created by Gateway. The SPA does **not** read the JWT.
- Requests use <code>credentials: 'include'</code>; mutating requests send <code>X-CSRF-Token</code>. The server checks trusted Origin and header presence.
- Gateway's production <code>ALLOWED_ORIGINS</code> includes <code>app.lithoapp.online</code>, <code>lithoapp.online</code> and <code>www.lithoapp.online</code> (all HTTPS).
- Upload uses <code>XMLHttpRequest</code> to display progress. Supported English audio formats are mp3/wav/m4a/flac up to **24,000,000 bytes**; Gateway validates and normalizes again.
- Job details poll <code>GET /jobs/{id}</code>, using <code>src/hooks/useJobPolling.js</code>; there is no job list API. Recent job IDs are stored browser-side per user for convenience, not as the authoritative job database.
- The browser **never retrieves result.md**. It only displays pipeline and email statuses; Gmail is the delivery channel.

## Screens and source map

| Route | User experience |
|---|---|
| <code>/</code> | Public landing page |
| <code>/register</code> / <code>/login</code> | Account creation and sign-in |
| <code>/app</code> | Protected audio submission and recent recording status |
| <code>/jobs/:id</code> | Protected progress tracker and email outcome |

| Source | Responsibility |
|---|---|
| <code>src/api/client.js</code> | API URL, cookie credentials, error normalization and XHR upload |
| <code>src/auth/AuthContext.jsx</code> | Session state and 401 handling |
| <code>src/lib/jobs.js</code> | Upload rules, status display and recent IDs |
| <code>src/hooks/useJobPolling.js</code> | Periodic status polling, backoff and visibility handling |
| <code>src/pages/</code> | Screens, including not-found |
| <code>src/components/</code> | UI shell, navigation, notifications |
| <code>wrangler.jsonc</code> | Cloudflare Worker static asset hosting |
| <code>vite.config.js</code> | Vite local dev API proxy |

## Local development (not production CD)

~~~bash
cd frontend
npm ci
npm run dev
# Check frontend code and build:
npm run lint
npm run build
~~~

Vite serves on <code>http://localhost:5173</code>. With no <code>VITE_API_URL</code> override, its <code>/api</code> proxy targets <code>GATEWAY_URL</code> (default <code>http://localhost:8000</code>). A local browser Origin must be included in the Gateway's allowed origins **in that development environment**. The production Gateway allowlist is intentionally restricted to the three HTTPS LithoApp domains.

## Operational caveats

A frontend page returning HTTP 200 is not proof its API calls work. Check browser DevTools Network for <code>/auth/login</code>, CORS preflight, request credentials and the effective build-time API base. The production CORS preflights for all three domains were verified on 2026-12-03, but the cookie login flow must still be exercised in an actual browser.

Read [HTTP API](../docs/api/README.md), [release runbook](../docs/operations/RELEASES.md) and [runtime architecture](../docs/architecture/README.md).
