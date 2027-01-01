# Changelog

All notable changes to **BD Civic MCP** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned

- First PyPI release (`pip install bd-civic-mcp` / `uvx bd-civic-mcp`).
- HTTP (streamable) MCP transport alongside stdio.
- River-gauge based flood data and GTFS bus feeds.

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

[Unreleased]: https://github.com/Tashin90/bd-civic-mcp/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Tashin90/bd-civic-mcp/releases/tag/v0.1.0
