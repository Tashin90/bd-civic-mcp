# Changelog

All notable changes to **BD Civic MCP** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned

- First PyPI upload (packaging is ready; see `docs/RELEASING.md`).
- Hosted remote MCP instance (transport is code-ready; not live yet).
- GTFS bus feeds.

## [0.2.0] - 2027-01-02

Advanced suite: Smart Agent tools, remote MCP transport, alerts,
community data packs, provenance and stronger real-data signals.
**Not published to PyPI and not hosted live yet.**

### Added

- **Smart Agent tools** (19 tools total): `plan_my_day`,
  `is_safe_to_travel`, `farmer_advisory`, `exam_day_assistant` — composite
  decisions with risk scores, factors and recommendations (en/bn/banglish).
- **Remote MCP transport**: `POST /mcp` JSON-RPC over HTTP (batch +
  notifications) and `GET /mcp` SSE stream in the FastAPI app, optional
  API-key auth (`X-API-Key` / Bearer). Code-ready; no hosted instance.
- **PyPI-ready packaging**: polished metadata, `uvx` docs, `MANIFEST.in`,
  `docs/RELEASING.md` checklist (incl. manual CI workflow YAML, since the
  GitHub App cannot push `.github/workflows/`).
- **Real-data upgrades**: Open-Meteo Flood API river discharge in
  `get_flood_risk`, sunrise/sunset in weather forecasts, and a
  `provenance` block (`source`, `fetched_at`, `confidence`, `is_live`,
  `is_estimate`) on every tool result.
- **Alert system**: SQLite subscriptions, threshold rules for flood /
  load-shedding / AQI / temperature / traffic, webhook delivery and
  Telegram-ready payloads (token via env only). MCP tools + CLI + REST.
- **Community data packs**: JSON/YAML packs (`BD_CIVIC_DATA_PACKS`) that
  add/override districts, bus routes, prices, emergency numbers and
  custom tools, with validation and examples.
- Dashboard: Smart Agent + alerts example chips, remote MCP docs.

## [0.1.0] - 2027-01-01

Initial release — an open-source MCP server for Bangladesh civic & public data.

### Added

- **MCP server** (`bd-civic-mcp`, also `python -m bd_civic_mcp`): manual
  Model Context Protocol implementation over stdio JSON-RPC 2.0 with a
  **zero-dependency core** — no SDK required.
- **12 civic tools**, each returning a machine-readable `data_label`
  (`real` / `estimate` / `simulated` / `sample`) and `source`:
  - `get_weather` — Open-Meteo live weather with offline fallback (`real`).
  - `get_air_quality` — Open-Meteo air quality / AQI (`real`).
  - `get_load_shedding_risk` — load-shedding risk estimate (`estimate`).
  - `get_traffic` — Dhaka traffic across 32 areas (`simulated`).
  - `plan_route_dhaka` — Dhaka route planning across the 32 areas (`simulated`).
  - `get_flood_risk` — flood-risk estimate (`estimate`).
  - `get_prayer_times` — Aladhan prayer times with offline fallback (`real`).
  - `get_exam_info` — SSC/HSC guidance; always verify with the official board.
  - `search_district` — search all 64 districts of Bangladesh.
  - `get_emergency_numbers` — national emergency contacts (999, 102, …).
  - `get_bus_routes_dhaka` — curated Dhaka bus routes.
  - `get_market_prices` — everyday market prices (`sample` estimate).
- **Trilingual output**: `lang` = `en` (English), `bn` (বাংলা), or
  `banglish` (Romanized Bengali) on every tool.
- **CLI** (`bd-civic`): one command per tool, e.g.
  `bd-civic weather Dhaka --lang banglish`.
- **Optional REST API + dashboard playground** (FastAPI):
  `pip install .[api]`, then `uvicorn bd_civic_mcp.api:app --port 8000`.
- **Docs**: hero banner, architecture diagram, and UI recreations under
  [`docs/`](docs/), plus this changelog and an MIT license.
- **Tests & tooling**: pytest suite and ruff configuration.
- **Deployment prepared** (not live yet): `Dockerfile` and `render.yaml`
  for one-click Render deployment of the API + dashboard.

[Unreleased]: https://github.com/Tashin90/bd-civic-mcp/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Tashin90/bd-civic-mcp/releases/tag/v0.2.0
[0.1.0]: https://github.com/Tashin90/bd-civic-mcp/releases/tag/v0.1.0
