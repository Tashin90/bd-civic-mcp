<p align="center">
  <img src="docs/banner.svg" alt="BD Civic MCP — Bangladesh civic & public data for AI assistants" width="100%">
</p>

<h1 align="center">🇧🇩 BD Civic MCP</h1>

<p align="center">
  <strong>Bangladesh civic &amp; public data for AI assistants — one open-source MCP server.</strong><br>
  Weather, air quality, load-shedding risk, Dhaka traffic, prayer times, districts, emergency numbers &amp; more.<br>
  বাংলাদেশের নাগরিক তথ্য এখন AI অ্যাসিস্ট্যান্টের হাতের মুঠোয়।
</p>

<p align="center">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-006a4e?style=for-the-badge&logo=python&logoColor=white">
  <img alt="Model Context Protocol" src="https://img.shields.io/badge/MCP-stdio%20JSON--RPC-004d2e?style=for-the-badge">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-f42a41?style=for-the-badge">
  <img alt="Version 0.2.0" src="https://img.shields.io/badge/version-0.2.0-006a4e?style=for-the-badge">
  <img alt="19 tools" src="https://img.shields.io/badge/tools-19-004d2e?style=for-the-badge">
  <img alt="64 districts" src="https://img.shields.io/badge/districts-64-006a4e?style=for-the-badge">
  <img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-f42a41?style=for-the-badge">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#connect-your-ai-client">Connect your AI client</a> ·
  <a href="#tools">Tools</a> ·
  <a href="#cli">CLI</a> ·
  <a href="#rest-api--dashboard">REST API &amp; dashboard</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#contributing">Contributing</a>
</p>

---

## Table of contents

- [Why BD Civic MCP?](#why-bd-civic-mcp)
- [Highlights](#highlights)
- [Quick start](#quick-start)
- [Connect your AI client](#connect-your-ai-client)
- [Tools](#tools)
- [Smart Agent tools](#smart-agent-tools)
- [Remote MCP (HTTP)](#remote-mcp-http)
- [Alerts](#alerts)
- [Community data packs](#community-data-packs)
- [Example conversation](#example-conversation)
- [CLI](#cli)
- [REST API & dashboard](#rest-api--dashboard)
- [Architecture](#architecture)
- [Data sources & honesty labels](#data-sources--honesty-labels)
- [Project structure](#project-structure)
- [Development](#development)
- [Deployment](#deployment)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Limitations](#limitations)
- [License](#license)
- [Author](#author)

---

## Why BD Civic MCP?

Ask an AI assistant *"Ajke Dhaka te brishti hobe?"*, *"Mirpur theke Motijheel jete kotokkhon lagbe?"* or *"Chattogram e Maghrib koytay?"* and it usually guesses — it has no live Bangladesh data, no district dataset, and no idea what load-shedding risk looks like today.

**BD Civic MCP** fixes that. It is a [Model Context Protocol](https://modelcontextprotocol.io) server that gives any MCP-capable AI client (Claude Desktop, Cursor, VS Code, …) **19 Bangladesh civic tools** from one place: real weather and air quality, prayer times, all **64 districts**, **32 Dhaka areas** for traffic and routing, emergency numbers, bus routes, market prices, and honest risk estimates for load-shedding and flooding.

Every answer carries **honesty labels** plus a **provenance block** (`source`, `fetched_at`, `confidence` 0–1, `is_live`, `is_estimate`) — so the AI (and you) always know how much to trust each figure. No silent hallucination dressed up as fact.

## Highlights

- 🧩 **True MCP server** — stdio JSON-RPC 2.0, works with Claude Desktop, Cursor, VS Code and any MCP client.
- 🪶 **Zero-dependency core** — the MCP server and CLI run on the Python standard library alone. No SDK, no heavy install.
- 🇧🇩 **Bangladesh-first** — 64 districts, 32 Dhaka areas, SSC/HSC guidance, 999 emergency numbers, curated Dhaka bus routes.
- 🌤️ **Real data where it exists** — Open-Meteo weather & air quality, Aladhan prayer times, each with an offline fallback.
- 🏷️ **Honest labels + provenance** — every response includes `labels`, `source`, `disclaimer` and `provenance` (`fetched_at`, `confidence`, `is_live`, `is_estimate`).
- 🧠 **Smart Agent tools** — `plan_my_day`, `is_safe_to_travel`, `farmer_advisory`, `exam_day_assistant`: composite decisions with risk scores and recommendations.
- 🔔 **Alerts** — local SQLite subscriptions (flood / load-shedding / AQI / temperature / traffic thresholds) with webhook + Telegram-ready delivery.
- 🌐 **Remote MCP ready** — JSON-RPC over HTTP at `POST /mcp` (+ SSE `GET /mcp`, optional API key) in the FastAPI app; hosting is your choice, none is live yet.
- 🧩 **Community data packs** — JSON/YAML packs add/override districts, bus routes, prices, emergency numbers and custom tools.
- 🗣️ **Trilingual** — every tool accepts `lang`: `en` (English), `bn` (বাংলা), or `banglish` (Romanized Bengali).
- 💻 **Three ways in** — MCP server for AI clients, `bd-civic` CLI for humans, optional FastAPI REST API + dashboard playground.
- 🔓 **MIT licensed** — free to use, fork, and build on.

## Quick start

> **Status:** v0.2.0 — packaging is **PyPI-ready** (see [docs/RELEASING.md](docs/RELEASING.md)) but **not published yet**, and there is **no hosted/remote instance live** — remote MCP is code-ready in the API. Install from source today (under a minute).

**From source (today):**

```bash
git clone https://github.com/Tashin90/bd-civic-mcp.git
cd bd-civic-mcp
pip install -e .
```

**From PyPI (once published):**

```bash
pip install bd-civic-mcp
# or run without installing:
uvx bd-civic-mcp
```

**Run the MCP server:**

```bash
bd-civic-mcp
# equivalent:
python -m bd_civic_mcp
```

The server speaks MCP over stdio — it waits for an AI client to connect (see below). To try it yourself first, use the CLI:

```bash
bd-civic weather Dhaka --lang banglish
# Dhaka te ekhon 31.4°C (feels like 36.1°C), akash angshik meghola. [real · Open-Meteo]
```

## Connect your AI client

Add BD Civic MCP to your client's MCP configuration. The generic shape is the same everywhere — an `mcpServers` entry whose `command` starts the server:

```json
{
  "mcpServers": {
    "bd-civic": {
      "command": "bd-civic-mcp"
    }
  }
}
```

Variants, depending on how you installed it:

```jsonc
// uvx (no install, once on PyPI)
{ "command": "uvx", "args": ["bd-civic-mcp"] }

// pip / from source, if bd-civic-mcp is not on PATH
{ "command": "python", "args": ["-m", "bd_civic_mcp"] }

// absolute path (most reliable on Windows / GUI apps)
{ "command": "/absolute/path/to/venv/bin/bd-civic-mcp" }
```

> 💡 GUI apps often don't inherit your shell `PATH`. If the client can't find `bd-civic-mcp`, use the absolute path to the executable inside your virtualenv (`.venv/bin/bd-civic-mcp` on macOS/Linux, `.venv\Scripts\bd-civic-mcp.exe` on Windows).

### Claude Desktop

Edit `claude_desktop_config.json` (Settings → Developer → Edit Config):

- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "bd-civic": {
      "command": "bd-civic-mcp"
    }
  }
}
```

Restart Claude Desktop; the 19 BD Civic tools appear under the tools (🔨) menu.

### Cursor

Create `.cursor/mcp.json` in your project (or `~/.cursor/mcp.json` globally):

```json
{
  "mcpServers": {
    "bd-civic": {
      "command": "bd-civic-mcp"
    }
  }
}
```

Then enable **bd-civic** under Cursor Settings → MCP.

### VS Code

Create `.vscode/mcp.json` in your workspace (note: VS Code uses the `servers` key):

```json
{
  "servers": {
    "bd-civic": {
      "type": "stdio",
      "command": "bd-civic-mcp"
    }
  }
}
```

Open Copilot Chat in Agent mode and the BD Civic tools become available.

## Tools

All 19 tools accept an optional `lang` argument: `"en"`, `"bn"`, or `"banglish"`. Every result includes `data_label` and `source` fields.

| Tool | What it does | Example arguments | Data label |
| --- | --- | --- | --- |
| `get_weather` | Current weather for a city/district, with offline fallback | `{"city": "Dhaka"}` | 🟢 `real` (Open-Meteo) |
| `get_air_quality` | Air quality index (AQI) & pollutants | `{"city": "Dhaka"}` | 🟢 `real` (Open-Meteo) |
| `get_load_shedding_risk` | Load-shedding risk level for an area | `{"area": "Mirpur"}` | 🟡 `estimate` |
| `get_traffic` | Dhaka traffic congestion across 32 areas | `{"area": "Mirpur"}` | 🔵 `simulated` |
| `plan_route_dhaka` | Route plan between two Dhaka areas | `{"from_area": "Mirpur", "to_area": "Motijheel"}` | 🔵 `simulated` |
| `get_flood_risk` | Flood-risk level for a district | `{"district": "Sylhet"}` | 🟡 `estimate` |
| `get_prayer_times` | Daily prayer times, with offline fallback | `{"city": "Chattogram"}` | 🟢 `real` (Aladhan) |
| `get_exam_info` | SSC/HSC exam guidance — verify with the official board | `{"exam": "HSC"}` | ⚪ guidance |
| `search_district` | Search all 64 districts (division, population, …) | `{"query": "khul"}` | ⚪ dataset |
| `get_emergency_numbers` | National emergency contacts (999, 102, …) | `{}` | ⚪ dataset |
| `get_bus_routes_dhaka` | Curated Dhaka bus routes | `{"from_area": "Mirpur", "to_area": "Gulistan"}` | ⚪ curated |
| `get_market_prices` | Everyday market prices (rice, egg, onion, …) | `{"item": "rice"}` | 🟠 `sample` estimate |
| `plan_my_day` | 🧠 Smart Agent day plan: weather+AQI+load-shedding+prayer+traffic, risk score, timeline | `{"city": "Dhaka", "area": "Farmgate"}` | 🟡 composite `estimate` |
| `is_safe_to_travel` | 🧠 Travel verdict safe/caution/avoid from weather+flood+route | `{"from_city": "Dhaka", "to_city": "Sylhet"}` | 🟡 `estimate` |
| `farmer_advisory` | 🧠 Farmer actions from weather+flood+sample prices | `{"district": "Rangpur", "crop": "rice"}` | 🟡 `estimate`/`sample` |
| `exam_day_assistant` | 🧠 Exam-day plan: leave-early minutes + checklist | `{"exam": "SSC", "city": "Dhaka"}` | 🟡 `estimate`/`guidance` |
| `check_alerts` | Evaluate alert subscriptions, optionally deliver | `{"deliver": true}` | local rules |
| `subscribe_alert` | Create a local alert subscription | `{"metric": "flood_risk", "place": "Sunamganj", "threshold": 60}` | local |
| `list_alert_subscriptions` | List stored alert subscriptions | `{}` | local |

## Smart Agent tools

<p align="center">
  <img src="docs/ui/smart-agent.svg" alt="Smart Agent tools: plan_my_day, is_safe_to_travel, farmer_advisory and exam_day_assistant cards with risk scores" width="920">
</p>

Four composite decision tools combine the civic tools into one answer with a
**risk score (0–100)**, factors and concrete recommendations — in English,
বাংলা or Banglish:

- **`plan_my_day`** — *"Ajke Dhaka te din ta kemon jabe?"* Weather, AQI,
  load-shedding risk, prayer timeline and Dhaka traffic in one plan.
- **`is_safe_to_travel`** — *"Dhaka theke Sylhet jawa ki safe?"* Verdict
  `safe` / `caution` / `avoid` from destination weather, flood risk and
  optional Dhaka route ETA.
- **`farmer_advisory`** — rain/flood-aware field actions (spraying, irrigation,
  drainage, harvest timing) plus sample market prices.
- **`exam_day_assistant`** — SSC/HSC/JSC/PSC exam-day plan: how many minutes
  early to leave, weather/traffic/load-shedding checks and a checklist.

```bash
bd-civic plan-day Dhaka --area Farmgate --lang banglish
bd-civic travel-safe Dhaka Sylhet
bd-civic farmer Rangpur --crop rice
bd-civic exam-day SSC --city Dhaka
```

## Remote MCP (HTTP)

The FastAPI app also speaks **MCP over HTTP** (streamable-HTTP basics), so a
hosted instance can serve AI clients without a local install. **Code-ready
only — no public instance is live yet**; host it yourself (Render/Docker
files included) when you want it.

```bash
pip install ".[api]"
BD_CIVIC_API_KEY=your-secret uvicorn bd_civic_mcp.api:app --port 8000

curl -X POST http://localhost:8000/mcp \
  -H "Content-Type: application/json" -H "X-API-Key: your-secret" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

- `POST /mcp` — single JSON-RPC message or batch; notifications return `202`.
- `GET /mcp` — Server-Sent Events stream (endpoint announcement + keepalives).
- Auth: optional `BD_CIVIC_API_KEY`, sent as `X-API-Key` or
  `Authorization: Bearer …`. Rate limiting applies as for other POSTs.
- Remote client config (clients that support streamable HTTP):

```json
{
  "mcpServers": {
    "bd-civic-remote": {
      "url": "https://your-host.example/mcp",
      "headers": { "X-API-Key": "your-secret" }
    }
  }
}
```

## Alerts

Subscribe to thresholds and get notified when conditions cross them —
stored **locally in SQLite** (`BD_CIVIC_ALERTS_DB`, default
`~/.bd-civic-mcp/alerts.db`), delivered by **webhook** or **Telegram**
(bot token via `BD_CIVIC_TELEGRAM_BOT_TOKEN` env only, never in code).

Metrics: `flood_risk`, `load_shedding_risk`, `aqi`, `temperature_c`,
`traffic_congestion`.

```bash
bd-civic alerts add flood_risk Sunamganj 60 --channel webhook --target https://example.com/hook
bd-civic alerts add aqi Dhaka 200 --channel telegram --target <chat-id>
bd-civic alerts list
bd-civic alerts check --deliver
```

Same via MCP tools (`subscribe_alert`, `list_alert_subscriptions`,
`check_alerts`) and REST (`GET/POST /api/alerts/subscriptions`,
`POST /api/alerts/check`). Run `check` from cron/Task Scheduler for periodic
alerts. Details: [docs/ALERTS.md](docs/ALERTS.md).

## Community data packs

Add or override local data without forking code: drop **JSON or YAML** packs
in a directory and point `BD_CIVIC_DATA_PACKS` at it. Packs can contribute
districts, bus routes, market prices, emergency numbers and **custom tools**
that appear in `tools/list` automatically.

```bash
export BD_CIVIC_DATA_PACKS=examples/data-packs
bd-civic packs list
bd-civic packs validate
bd-civic tools        # custom pack tools included
```

Schema, validation rules and examples: [docs/DATA_PACKS.md](docs/DATA_PACKS.md)
and [`examples/data-packs/`](examples/data-packs/). Pack content is labelled
`community-data-pack`/`sample` in results — verify before relying on it.

## Example conversation

<p align="center">
  <img src="docs/ui/mcp-client.svg" alt="An AI assistant answering a Banglish question using BD Civic MCP tools" width="820">
</p>

> **You:** Ajke Dhaka theke Chattogram jabo. Weather, traffic ar namaz er time ta bolo to.
>
> **Assistant** *(calls `get_weather`, `get_traffic`, `get_prayer_times`)*: Dhaka te ekhon 31.4°C, angshik meghola — brishtir somvabona kom. `[real · Open-Meteo]` Mirpur diye traffic heavy (4/5), ~9 km/h; airport road diye gele somoy bachbe. `[simulated]` Chattogram e Maghrib 6:12 PM, Esha 7:34 PM. `[real · Aladhan]` Safe journey!

## CLI

The `bd-civic` CLI exposes the same tools for humans and scripts:

<p align="center">
  <img src="docs/ui/cli.svg" alt="bd-civic CLI examples in a terminal" width="820">
</p>

| Command | Example |
| --- | --- |
| `bd-civic weather <city>` | `bd-civic weather Dhaka --lang banglish` |
| `bd-civic air <city>` | `bd-civic air Dhaka` |
| `bd-civic load-shedding <city>` | `bd-civic load-shedding Dhaka` |
| `bd-civic traffic <area>` | `bd-civic traffic Mirpur` |
| `bd-civic route <from> <to>` | `bd-civic route Mirpur Motijheel` |
| `bd-civic flood <district>` | `bd-civic flood Sylhet` |
| `bd-civic prayer <city>` | `bd-civic prayer Chattogram --lang bn` |
| `bd-civic exam <SSC\|HSC>` | `bd-civic exam HSC` |
| `bd-civic district <query>` | `bd-civic district khul` |
| `bd-civic emergency` | `bd-civic emergency` |
| `bd-civic bus --from <from> --to <to>` | `bd-civic bus --from Mirpur --to Gulistan` |
| `bd-civic prices [item]` | `bd-civic prices rice` |
| `bd-civic plan-day <city>` | `bd-civic plan-day Dhaka --lang banglish` |
| `bd-civic travel-safe <from> <to>` | `bd-civic travel-safe Dhaka Sylhet` |
| `bd-civic farmer <district>` | `bd-civic farmer Rangpur --crop rice` |
| `bd-civic exam-day <exam>` | `bd-civic exam-day SSC` |
| `bd-civic alerts add/list/check` | `bd-civic alerts check --deliver` |
| `bd-civic packs list/validate` | `bd-civic packs validate` |

Common flags: `--lang en|bn|banglish` and `--json` for machine-readable output. Run `bd-civic --help` for the full reference.

## REST API & dashboard

Prefer HTTP? Install the optional API extra and run the FastAPI app — it serves the same 19 tools as REST endpoints plus a browser **dashboard playground** for trying them live:

```bash
pip install .[api]
uvicorn bd_civic_mcp.api:app --port 8000
```

Then open:

- **Dashboard playground:** <http://localhost:8000>
- **Interactive API docs (Swagger):** <http://localhost:8000/docs>
- **Health check:** <http://localhost:8000/healthz>

<p align="center">
  <img src="docs/ui/playground.svg" alt="BD Civic MCP dashboard playground — pick a tool, run it, see the labelled JSON result" width="920">
</p>

```bash
# list tools
curl "http://localhost:8000/api/tools"

# call any tool by name
curl -X POST "http://localhost:8000/api/tools/get_weather" \
  -H "Content-Type: application/json" \
  -d '{"city": "Dhaka", "lang": "banglish"}'

# convenience endpoints
curl "http://localhost:8000/api/weather?city=Dhaka&lang=banglish"
```

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="BD Civic MCP architecture: AI clients, CLI and dashboard share one 19-tool core backed by Open-Meteo, Aladhan and bundled datasets" width="920">
</p>

One shared tool core, three front doors:

- **MCP server** — manual stdio JSON-RPC 2.0 implementation, zero third-party dependencies.
- **CLI** — `bd-civic`, a thin adapter over the same tools.
- **REST API + dashboard** — optional FastAPI layer (`pip install .[api]`).

Tools draw on live APIs (Open-Meteo, Aladhan) where they exist and on bundled datasets (64 districts, 32 Dhaka areas, curated bus routes) elsewhere — always labelled.

## Data sources & honesty labels

We would rather label an estimate as an estimate than dress it up as fact. Every tool response includes `labels`, `source`, `disclaimer` and a `provenance` block (`fetched_at`, `confidence`, `is_live`, `is_estimate`):

| Label | Meaning | Used by |
| --- | --- | --- |
| 🟢 `real` | Live data from a public API (with offline fallback if unreachable) | `get_weather`, `get_air_quality` (Open-Meteo); `get_prayer_times` (Aladhan) |
| 🟡 `estimate` | Modelled estimate from known patterns — indicative, not measured | `get_load_shedding_risk`, `get_flood_risk` |
| 🔵 `simulated` | Realistic simulation; no live sensor feed exists yet | `get_traffic`, `plan_route_dhaka` (32 Dhaka areas) |
| 🟠 `sample` | Sample/typical values, not today's market rate | `get_market_prices` |
| ⚪ dataset / curated | Bundled reference data, maintained in this repo | `search_district` (64 districts), `get_emergency_numbers`, `get_bus_routes_dhaka`, `get_exam_info` |

For `get_exam_info`, always confirm dates and routines with your **official education board** — guidance here is a starting point, never the final word.

## Project structure

```text
bd-civic-mcp/
├── src/
│   └── bd_civic_mcp/        # package: MCP server, tools, CLI, optional API
│       ├── __main__.py      # python -m bd_civic_mcp
│       ├── server.py        # MCP stdio JSON-RPC server (zero-dep)
│       ├── tools.py         # the 19 civic + smart-agent tools
│       ├── alerts.py        # alert rules engine (SQLite, webhook/Telegram)
│       ├── datapacks.py     # community JSON/YAML data packs
│       ├── data.py          # 64 districts, 32 Dhaka areas, datasets
│       ├── cli.py           # bd-civic CLI
│       └── api.py           # optional FastAPI REST API
├── dashboard/               # dashboard playground (served by the API)
├── examples/data-packs/     # example community data packs (JSON + YAML)
├── tests/                   # pytest suite
├── docs/                    # banner, architecture & UI visuals
│   └── ui/                  # playground / CLI / MCP-client recreations
├── Dockerfile               # container image for the API + dashboard
├── render.yaml              # Render blueprint (deployment prepared)
├── pyproject.toml
├── CHANGELOG.md
└── LICENSE                  # MIT
```

## Development

```bash
git clone https://github.com/Tashin90/bd-civic-mcp.git
cd bd-civic-mcp

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -e ".[api,dev]"
pytest                           # run the test suite
ruff check .                     # lint
```

The core package must stay **zero-dependency** — new runtime dependencies belong in optional extras (like `[api]`), never in the MCP/CLI path.

## Deployment

Deployment is **prepared but not live yet** — honestly, there is no public hosted instance today. When you're ready:

- **Render:** the included `render.yaml` blueprint deploys the FastAPI API + dashboard as a web service (free tier works).
- **Docker:**

  ```bash
  docker build -t bd-civic-mcp .
  docker run -p 8000:8000 bd-civic-mcp
  ```

- **MCP clients** don't need hosting at all — the stdio server runs locally next to your AI client.

## Roadmap

- [x] **PyPI-ready packaging** — metadata, `uvx` docs and [release checklist](docs/RELEASING.md); actual publish still pending maintainer upload.
- [ ] **Richer district data** — upazilas, hospitals, schools, local services for all 64 districts.
- [ ] **GTFS bus data** — real Dhaka bus routes/schedules instead of curated samples.
- [x] **River-discharge flood signal** — Open-Meteo Flood API (GloFAS) discharge in `get_flood_risk`; still an estimate, not an official warning.
- [ ] **Bangla voice** — speak Bangla/Banglish, hear the answer back.
- [x] **Response caching** — TTL cache in the HTTP client; smarter upstream rate-limit handling still welcome.
- [x] **HTTP MCP transport** — `POST /mcp` + SSE `GET /mcp` in the API app (code-ready; no hosted instance live yet).
- [ ] **More live sources** — load-shedding schedules, train times, Eid/holiday calendar.

## Contributing

PRs are welcome — this project gets better with every district, route, and data source the community adds. 🇧🇩

1. Fork the repo and create a branch: `git checkout -b feat/my-improvement`.
2. Make your change; keep the core zero-dependency and label your data honestly (`labels` + `provenance`).
3. Run `pytest` and `ruff check .`.
4. Open a pull request describing what changed and where the data comes from.

Good first contributions: correcting district facts, adding bus routes, improving Bangla/Banglish phrasing, or wiring a new public data source.

## Limitations

- Traffic and routing are **simulated** (no public live feed for Dhaka yet) — treat times as indicative.
- Load-shedding and flood outputs are **estimates**, not official schedules or warnings. For flood safety, follow official Bangladesh Water Development Board / disaster-management announcements.
- Market prices are **sample** values, not today's bazaar rates.
- Exam info is **guidance only** — always verify with your official education board.
- Live tools need internet for `real` data; offline they fall back to bundled estimates and say so in `labels`/`source`/`provenance`.

## License

[MIT](LICENSE) © 2027 [Tashin90](https://github.com/Tashin90). Free to use, modify, and distribute — attribution appreciated.

## Author

Built by [Tashin90](https://github.com/Tashin90)

<p align="center"><sub>Made with ❤️ in Bangladesh · v0.2.0 · <a href="CHANGELOG.md">Changelog</a></sub></p>
