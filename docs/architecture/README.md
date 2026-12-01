# Architecture

```mermaid
flowchart LR
  U[Browser] --> F[Cloudflare Workers frontend]
  F --> T[Cloudflare Tunnel]
  T --> G[Gateway]
  G --> DB[(PostgreSQL)]
  G --> Q[(RabbitMQ)]
  Q -->|audio.ready| W[Transcriber]
  W -->|transcript.ready| Q
  Q -->|transcript.ready| R[Renderer]
  R -->|document.ready| Q
  Q -->|document.ready| G
  G -->|SMTP attachment| M[User email]
  G --- V[(ONE shared volume)]
  W --- V
  R --- V
```

Three application services: gateway, transcriber, renderer. Infrastructure: PostgreSQL, RabbitMQ, Cloudflare Tunnel. Only status travels back to browser. Detailed Compose wiring: `devops/deployment/README.md`.
