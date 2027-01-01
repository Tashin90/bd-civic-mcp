# Deployment — BD Civic MCP

BD Civic MCP has two layers:

| Layer | What it is | Dependencies |
|---|---|---|
| **MCP stdio server** (the core) | Plugs into MCP clients (Claude Desktop, Cursor, …) | **Zero** — pure Python stdlib |
| **HTTP API + dashboard** (optional) | FastAPI app in `src/bd_civic_mcp/api.py` + static playground in `dashboard/` | The `api` extra (`pip install ".[api]"`) |

> **Status:** deployment files in this repo (`Dockerfile`, `docker-compose.yml`,
> `render.yaml`) are **prepared only — nothing has been deployed** from this
> checkout. Follow the steps below when you decide to go live.

## Honesty labels (read this first)

- Some tools return **demo / simulated / estimated** data (for example traffic,
  load-shedding risk or market prices when no live feed is wired up). Tools
  label this in their own output (`labels`, `source` and `disclaimer` fields), the
  dashboard shows a visible badge, and the API passes results through
  unchanged. **Nothing here is an official government feed.**
- Emergency numbers, flood risk and exam information must always be verified
  against official sources before acting on them.
- The API's rate limit is a simple **in-memory, per-process** counter. It is
  demo-grade abuse protection, not a production gateway.
- `BD_CIVIC_API_KEY` is optional. Without it, anyone who can reach the API can
  run tools via `POST /api/tools/{name}`.

## 1. Local MCP usage (stdio, zero dependencies)

```bash
git clone <this-repo> bd-civic-mcp
cd bd-civic-mcp
pip install .            # or: pip install -e .  for development
```

Then add the server to your MCP client config (for Claude Desktop this is
`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "bd-civic": {
      "command": "bd-civic-mcp"
    }
  }
}
```

Notes:

- If the client can't find `bd-civic-mcp` on `PATH`, use the full path to the
  executable inside your virtualenv (e.g. `/path/to/.venv/bin/bd-civic-mcp`).
- Check `README.md` / `pyproject.toml` for the exact console-script name of
  your version — if it differs, use that name as `command`.

## 2. Local HTTP API + dashboard

```bash
pip install ".[api]"
uvicorn bd_civic_mcp.api:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000> for the tools playground. API surface:

| Endpoint | Description |
|---|---|
| `GET /healthz` | Liveness probe (Docker/Render health checks) |
| `GET /api/health` | Service info, version, tool count |
| `GET /api/tools` | All tools with `name`, `description`, `inputSchema` |
| `POST /api/tools/{name}` | Run a tool: `{"arguments": {...}}` |
| `GET /api/weather?city=Dhaka` | Convenience wrapper |
| `GET /api/traffic?area=Mirpur-10` | Convenience wrapper |
| `GET /api/district?q=Sylhet` | Convenience wrapper |
| `GET /api/emergency` | Convenience wrapper |
| `GET /api/docs` | Interactive OpenAPI docs |

Examples:

```bash
curl http://localhost:8000/api/tools

curl -X POST http://localhost:8000/api/tools/get_weather \
  -H "Content-Type: application/json" \
  -d '{"arguments": {"city": "Dhaka"}}'

# If BD_CIVIC_API_KEY is set, POSTs also need:
#   -H "X-API-Key: <your key>"
```

Errors: unknown tool → `404`, bad arguments → `400` (the core raises
`ValueError`), missing/invalid API key → `401`, rate limit → `429` with
`Retry-After`. Every response carries an `X-Request-ID` header and standard
security headers (CSP, `nosniff`, frame denial, …).

You can also open `dashboard/index.html` directly from disk (`file://`) — it
will talk to `http://localhost:8000`, or to `?api=https://your-api.example.com`
if you pass that query parameter. If the API is down, the dashboard falls back
to a built-in tool list so the UI stays explorable (running tools still needs
the API).

## 3. Docker

```bash
docker build -t bd-civic-mcp .
docker run --rm -p 8000:8000 bd-civic-mcp
# or, with Compose:
cp .env.example .env   # optional; edit values first
docker compose up --build
```

Then open <http://localhost:8000>. The image is `python:3.12-slim`, runs as a
non-root user, installs `.[api]`, copies `dashboard/` to `/app/dashboard`,
honours `$PORT`, and health-checks `/healthz` with the Python stdlib (the slim
image has no curl/wget).

## 4. Render (free tier, prepared — not deployed)

`render.yaml` in the repo root is a ready Render Blueprint for a free Python
web service named `bd-civic-mcp-api`:

- build: `pip install ".[api]"`
- start: `uvicorn bd_civic_mcp.api:app --host 0.0.0.0 --port $PORT`
- health check path: `/healthz`
- `CORS_ORIGINS` and `BD_CIVIC_API_KEY` are `sync: false` — set them in the
  Render dashboard, never in git.

To deploy when you're ready:

1. Push this repo to GitHub.
2. In [Render](https://render.com): **New → Blueprint**, connect the repo,
   and Apply. (Or **New → Web Service** and copy the build/start commands
   from `render.yaml` by hand.)
3. In the service's **Environment** tab, set `CORS_ORIGINS` (restrict it to
   your dashboard origin if the API should not be world-readable from
   browsers) and optionally `BD_CIVIC_API_KEY` to lock down POSTs.
4. Wait for the first deploy, then verify:
   `https://bd-civic-mcp-api.onrender.com/healthz` and
   `https://bd-civic-mcp-api.onrender.com/api/tools`.
   (The exact subdomain depends on availability; Render shows the real URL.)

Free-tier caveats: the service **spins down when idle**, so the first request
after a quiet period can take ~30–60 s (cold start), and free instances have
limited CPU/RAM. That's fine for a demo/playground; use a paid instance (or
Docker on your own host) for anything production-like.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | Port uvicorn binds to (set automatically by Render/Docker) |
| `CORS_ORIGINS` | `*` | Comma-separated browser origins allowed to call the API. Restrict in production |
| `BD_CIVIC_API_KEY` | _(unset)_ | If set, `POST /api/tools/{name}` requires header `X-API-Key`. GETs stay open |
| `RATE_LIMIT_PER_MINUTE` | `60` | Max POSTs per IP per minute (in-memory, per process). `0` disables |
| `DASHBOARD_DIR` | _(auto-detected)_ | Path to `dashboard/`. Auto-detection covers repo checkout, Docker (`/app/dashboard`) and Render (`dashboard` relative to the working directory); set only for unusual layouts |

See `.env.example` for a copy-paste starting point.

## Security checklist before exposing publicly

- [ ] Set `BD_CIVIC_API_KEY` if tool execution should not be public.
- [ ] Restrict `CORS_ORIGINS` to your own dashboard origin(s).
- [ ] Put the service behind HTTPS (Render does this automatically).
- [ ] Remember the rate limit is per-process — add a real gateway/WAF if you
      expect abuse.
- [ ] Keep the honesty labels: never present simulated estimates as official
      figures in your own UI or docs.
