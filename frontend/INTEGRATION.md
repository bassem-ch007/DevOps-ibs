# Frontend integration template

**Owner:** frontend branch. Framework choice belongs to the frontend developer; proposed folders are mock organization only:

```text
frontend/
├── src/
│   ├── api/          # HTTP client + typed gateway responses
│   ├── auth/         # Login/session views
│   ├── features/
│   │   └── jobs/     # Upload audio, render choice, job progress
│   ├── components/   # Reusable UI
│   └── pages/        # Login/upload/job status
├── public/           # Static web assets
├── tests/
└── wrangler.jsonc    # Added by frontend team when framework is chosen
```

Gateway API: `https://api.lithoapp.online` through Cloudflare Tunnel. Frontend at `https://app.lithoapp.online`. Use `credentials: "include"`, a host-only Secure HttpOnly cookie, explicit gateway CORS and CSRF protection. Never copy JWT, SMTP secrets, database credentials or Groq credentials into frontend.

```http
POST /auth/login
POST /jobs                  # multipart: audio + render_type
GET  /jobs/{job_id}         # status and email_status ONLY
```

The returned job identifier is used to poll. Render types are allowlisted. On final success, show the user that a Markdown attachment was **accepted by SMTP** for their registered address. The browser must **not** receive Markdown file bytes or a download link.

JSON examples: [devops/deployment/EVENT_CONTRACT.md](../devops/deployment/EVENT_CONTRACT.md). Frontend doesn't connect to RabbitMQ or Postgres and doesn't mount shared volumes.
