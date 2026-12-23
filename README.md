# CYRO-AI MVP

Cyrotics business copilot starter: authenticated lead CRM, Ollama-based lead scoring and outreach drafting, project onboarding checklist generation, and MCP tools.

## Architecture constraint
Free serverless web hosting (Vercel Hobby) and persistent containers (Ollama, PostgreSQL, n8n, MCP) are not the same thing:
- **Works on Vercel (free Hobby tier):** The FastAPI backend and `/dashboard/` UI in `api/`.
- **Needs external free-tier service:** PostgreSQL (`DATABASE_URL` — e.g. Neon or Supabase free tier; SQLite is NOT safe on Vercel's ephemeral filesystem).
- **Cannot run on Vercel Hobby:** Persistent Ollama (`qwen2.5:3b`), `n8n`, and the standalone long-running MCP server (`api/app/mcp_server.py`). Run Ollama on a Cyrotics-controlled PC/server connected through an authenticated private tunnel/VPN, and never expose unauthenticated Ollama or MCP directly to the public internet.

For a zero-cost all-in-one proof of concept, run all services locally using Docker Compose.

## Local start (Docker Compose)
1. Copy `.env.example` to `.env` and replace **all** placeholder passwords and secrets (`DB_PASSWORD`, `SECRET_KEY` 32+ chars, `ADMIN_PASSWORD` 12+ chars, `N8N_ENCRYPTION_KEY`).
2. `docker compose up --build -d`
3. `docker compose exec ollama ollama pull qwen2.5:3b`
4. Dashboard: `http://localhost:8000/dashboard/` · API docs: `http://localhost:8000/docs` · Health: `http://localhost:8000/health` · n8n: `http://localhost:5678`
5. Login via dashboard or `POST /auth/login` (supports both JSON and OAuth2 form login for Swagger UI `/docs`).
6. For `n8n/lead-followup-workflow.json`, set `CYRO_API_TOKEN` in `.env` after obtaining a JWT token, restart `n8n`, import the JSON workflow, and review before activating.

## Free hosting on Vercel (API + Dashboard)
This repo includes `api/pyproject.toml` (`[tool.vercel] entrypoint = "app.main:app"`) and `api/vercel.json`, with a lean `api/requirements.txt` (MCP CLI deps are isolated in `api/requirements-mcp.txt`).

1. Provision a free-tier managed PostgreSQL database (for example Neon or Supabase) and copy its connection string (`postgres://...` and `postgresql://...` URLs are automatically normalized to `postgresql+psycopg://...`).
2. Push this repository to GitHub (confirm `.env` is NOT committed — it is in `.gitignore`).
3. Import the repo into Vercel and set **Root Directory** to `api`.
4. Add these **Environment Variables** in Vercel Project Settings:
   - `DATABASE_URL` = your managed PostgreSQL URL (use pooled URL if provided)
   - `SECRET_KEY` = random 32+ character string
   - `BOOTSTRAP_ADMIN` = `true` (set to `false` after first login if desired)
   - `ADMIN_USERNAME` = `admin`
   - `ADMIN_PASSWORD` = strong password (12+ chars)
   - `ADMIN_EMAIL` = your real admin email
   - `ACCESS_TOKEN_MINUTES` = `480`
   - `CORS_ORIGINS` = `https://<your-vercel-domain>` (comma-separated if multiple)
   - `OLLAMA_BASE_URL` = your authenticated private tunnel URL to Ollama (optional; CRM works without it, AI endpoints return `502` while offline)
   - `OLLAMA_MODEL` = `qwen2.5:3b`
   - `OLLAMA_API_KEY` = optional Bearer token if your Ollama tunnel/proxy or hosted endpoint requires auth
   - `OLLAMA_TIMEOUT_SECONDS` = `120` (Vercel Hobby Fluid Compute max is 300s `[TO VERIFY]` against current plan limits)
5. Deploy. Open `https://<your-vercel-domain>/dashboard/`, `/docs`, and `/health`.

**Important:** Never expose local Ollama (`11434`) directly to the public internet without authentication/TLS/tunnel protection.

## MVP endpoints
- `GET /` · `GET /health`
- `POST /auth/login` (JSON or form-encoded) · `GET /auth/me`
- `POST /users` (admin)
- `POST /leads` · `GET /leads` · `PATCH /leads/{id}`
- `POST /leads/{id}/score` (weighted rubric from `AGENTS.md`)
- `POST /leads/{id}/draft-outreach` (draft only; human approval required)
- `POST /projects/onboard` (admin/manager/project) · `GET /projects` · `GET /projects/{id}`

## MCP tools (local / separate container host)
`api/requirements-mcp.txt` pins `mcp[cli]>=1.26.0,<2.0.0` (supports `streamable-http` introduced in `1.8.0` while staying on the v1.x `FastMCP` API; plan migration to v2 `MCPServer` when ready).
Tools: `search_leads`, `create_lead`, `draft_outreach`, `project_onboarding_draft`.

This is a starter, not a fully autonomous production CRM. Gmail, WhatsApp, tender portals, accounting and payment integrations need credentials and separate approved workflows. Outbound communications, quotations, tender submissions, POs and financial actions require human approval.
