# Frontend

**Owner branch:** `frontend`.

Cloudflare Workers-hosted frontend. The frontend team may choose and document its framework (React/Vite etc. are options, not mandatory).

**Interface:** `https://api.lithoapp.online` gateway. Use credentials-enabled browser requests and HttpOnly cookie authentication. Implement login/register (if enabled), authenticated audio upload with `render_type`, job status polling and SMTP success/failure. **No Markdown preview or download**.

Add application files, tests, framework and Wrangler configuration under this directory. Keep model keys, SMTP secrets and JWT signing key out of frontend code.
