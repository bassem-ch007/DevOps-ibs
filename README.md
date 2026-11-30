# Transcript App

A web-based audio transcription platform that allows
authenticated users to upload audio files, generate
transcriptions, and download structured Markdown reports.

## Architecture

The application follows a microservice architecture
within a shared monorepository.

### Application Services

- Frontend: React + TypeScript + Vite
- Core Backend: FastAPI
- AI Transcription Service: Python + Groq API

### Infrastructure

- PostgreSQL
- RabbitMQ
- Docker and Docker Compose
- Terraform
- Ansible
- Cloudflare

## Project Structure

```text
transcript-app/
├── frontend/
├── backend/
│   ├── core-service/
│   └── ai-service/
├── infrastructure/
│   ├── docker/
│   ├── terraform/
│   └── ansible/
├── docs/
│   └── architecture/
├── .gitignore
└── README.md