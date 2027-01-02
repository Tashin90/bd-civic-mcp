"""HTTP API + dashboard host for BD Civic MCP.

This module is the *optional* web layer. The core MCP stdio server is
zero-dependency; this file requires the ``api`` extra::

    pip install ".[api]"
    uvicorn bd_civic_mcp.api:app --host 0.0.0.0 --port 8000

Endpoints
---------
GET  /healthz                  liveness probe (used by Docker / Render)
GET  /api/health               service info + tool count
GET  /api/tools                list of MCP tools (name, description, inputSchema)
POST /api/tools/{name}         run a tool: {"arguments": {...}} -> result dict
GET  /api/weather?city=Dhaka   convenience wrappers around single tools
GET  /api/traffic?area=Mirpur-10
GET  /api/district?q=Sylhet
GET  /api/emergency
POST /mcp                      Remote MCP (JSON-RPC 2.0 over HTTP, streamable basics)
GET  /mcp                      MCP SSE stream (endpoint + keepalive events)
GET  /api/alerts/subscriptions list alert subscriptions
POST /api/alerts/subscriptions create an alert subscription
POST /api/alerts/check         evaluate alerts, optionally deliver
GET  /                         static dashboard (if the dashboard/ dir is found)

Environment variables
---------------------
CORS_ORIGINS            comma-separated allowed origins (default "*")
BD_CIVIC_API_KEY        if set, POST requests must send header X-API-Key
RATE_LIMIT_PER_MINUTE   max POST requests per IP per minute (default 60, 0 = off)
DASHBOARD_DIR           path to the dashboard/ directory (auto-detected otherwise)

Honesty note: tool results may contain demo/simulated data. Every tool is
responsible for labelling its own output (``labels`` / ``source`` /
``disclaimer`` fields); this layer passes results through unchanged and
never upgrades an estimate into an official figure.
"""

from __future__ import annotations

import hmac
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import JSONResponse, Response, StreamingResponse
    from fastapi.staticfiles import StaticFiles
except ImportError as exc:  # pragma: no cover - exercised only without the extra
    raise ImportError(
        "bd_civic_mcp.api requires FastAPI, which is an optional extra. "
        'Install it with:  pip install "bd-civic-mcp[api]"  '
        '(from a checkout:  pip install ".[api]"). '
        "The MCP stdio server itself has zero dependencies and does not need this."
    ) from exc

logger = logging.getLogger("bd_civic_mcp.api")

SERVICE_NAME = "bd-civic-mcp-api"


# ---------------------------------------------------------------------------
# Core tools interface (lazy import so /healthz works even if core is broken)
# ---------------------------------------------------------------------------

def _load_tools_module():
    """Import bd_civic_mcp.tools or raise a clear 503."""
    try:
        from bd_civic_mcp import tools as tools_module
    except Exception as exc:  # ImportError or a bug in core import-time code
        logger.exception("Failed to import bd_civic_mcp.tools")
        raise HTTPException(
            status_code=503,
            detail=f"Core tools module unavailable: {exc}",
        ) from exc
    return tools_module


def _list_tools() -> list[dict[str, Any]]:
    tools_module = _load_tools_module()
    try:
        tools = tools_module.list_tools()
    except Exception as exc:
        logger.exception("list_tools() failed")
        raise HTTPException(status_code=503, detail=f"list_tools() failed: {exc}") from exc
    if not isinstance(tools, list):
        raise HTTPException(status_code=503, detail="list_tools() did not return a list")
    return tools


def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    tools_module = _load_tools_module()
    known = {t.get("name") for t in _list_tools()}
    if name not in known:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown tool: {name!r}. See GET /api/tools for available tools.",
        )
    try:
        result = tools_module.call_tool(name, arguments)
    except ValueError as exc:
        # Core contract: ValueError = unknown tool / bad input.
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Tool %s raised an unexpected error", name)
        raise HTTPException(
            status_code=500, detail=f"Tool {name!r} failed unexpectedly."
        ) from exc
    if not isinstance(result, dict):
        # Be forgiving about the core contract, but keep the wire format a dict.
        return {"result": result}
    return result


def _tool_schema(name: str) -> dict[str, Any]:
    for tool in _list_tools():
        if tool.get("name") == name:
            schema = tool.get("inputSchema") or tool.get("input_schema") or {}
            return schema if isinstance(schema, dict) else {}
    return {}


def _pick_argument(
    tool_name: str, candidates: list[str], value: Any, arguments: dict[str, Any]
) -> None:
    """Set ``value`` under whichever candidate key the tool's schema declares.

    Convenience endpoints should not hard-depend on the core's exact
    parameter names (``city`` vs ``location`` vs ``query`` vs ``q`` ...),
    so we inspect the live inputSchema and adapt. If the schema declares
    none of the candidates, fall back to the first candidate name.
    """
    if value is None or value == "":
        return
    properties = _tool_schema(tool_name).get("properties") or {}
    for candidate in candidates:
        if candidate in properties:
            arguments[candidate] = value
            return
    arguments[candidates[0]] = value


def _add_lang(tool_name: str, lang: str | None, arguments: dict[str, Any]) -> None:
    if not lang:
        return
    properties = _tool_schema(tool_name).get("properties") or {}
    for key in ("lang", "language", "locale"):
        if key in properties:
            enum = (properties.get(key) or {}).get("enum")
            if not enum or lang in enum:
                arguments[key] = lang
            return


def _package_version() -> str | None:
    try:
        from bd_civic_mcp import __version__

        return str(__version__)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# App + middleware
# ---------------------------------------------------------------------------

app = FastAPI(
    title="BD Civic MCP API",
    description=(
        "HTTP playground/API for the BD Civic MCP tools (Bangladesh civic data). "
        "Results may include demo/simulated data where a tool labels it as such; "
        "nothing here is an official government feed."
    ),
    version=_package_version() or "0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)


def _cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "*").strip()
    if not raw:
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "X-Request-ID",
                   "Authorization", "Mcp-Session-Id"],
)


@app.middleware("http")
async def security_and_request_id(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "").strip()
    request_id = incoming[:64] if incoming else uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/docs"):
        # FastAPI's Swagger UI loads its JS/CSS from a CDN; allow exactly
        # that on the docs page only. The dashboard itself is CDN-free and
        # stays under the strict policy below.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com; "
            "connect-src 'self'; base-uri 'self'; frame-ancestors 'none'"
        )
    else:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; font-src 'self'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
    logger.info(
        "%s %s -> %s (%.1f ms) [%s]",
        request.method,
        request.url.path,
        response.status_code,
        (time.perf_counter() - started) * 1000,
        request_id,
    )
    return response


# ---------------------------------------------------------------------------
# Rate limiting + optional API key (POST only)
# ---------------------------------------------------------------------------

def _rate_limit_per_minute() -> int:
    try:
        return int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))
    except ValueError:
        return 60


# Simple in-memory sliding window. Per-process only: with multiple workers /
# instances each has its own counter. Good enough for a public demo; put a
# real gateway in front for production abuse protection.
_post_hits: dict[str, deque[float]] = defaultdict(deque)


def _check_rate_limit(request: Request) -> None:
    limit = _rate_limit_per_minute()
    if limit <= 0:
        return
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    window = _post_hits[client_ip]
    while window and now - window[0] >= 60:
        window.popleft()
    if len(window) >= limit:
        retry_after = max(1, int(60 - (now - window[0])) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: max {limit} POST requests/minute per IP.",
            headers={"Retry-After": str(retry_after)},
        )
    window.append(now)


def _check_api_key(request: Request) -> None:
    expected = os.environ.get("BD_CIVIC_API_KEY", "").strip()
    if not expected:
        return  # open demo mode; GET endpoints are always open
    provided = request.headers.get("x-api-key", "")
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid X-API-Key header.",
        )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/healthz", tags=["meta"])
async def healthz() -> dict[str, Any]:
    """Liveness probe. Deliberately does not touch the tools module."""
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/api/health", tags=["meta"])
async def api_health() -> dict[str, Any]:
    tools_count: int | None = None
    tools_error: str | None = None
    try:
        tools_count = len(_list_tools())
    except HTTPException as exc:
        tools_error = str(exc.detail)
    return {
        "status": "ok" if tools_error is None else "degraded",
        "service": SERVICE_NAME,
        "version": _package_version(),
        "tools_count": tools_count,
        "tools_error": tools_error,
        "api_key_required_for_post": bool(os.environ.get("BD_CIVIC_API_KEY", "").strip()),
        "rate_limit_per_minute": _rate_limit_per_minute(),
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "note": (
            "Tool results may contain demo/simulated data where labelled by "
            "the tool. This API is not an official government service."
        ),
    }


@app.get("/api/tools", tags=["tools"])
async def get_tools() -> dict[str, Any]:
    tools = _list_tools()
    return {"tools": tools, "count": len(tools)}


@app.post("/api/tools/{name}", tags=["tools"])
async def post_tool(name: str, request: Request) -> JSONResponse:
    _check_api_key(request)
    _check_rate_limit(request)

    raw = await request.body()
    if not raw.strip():
        payload: Any = {}
    else:
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail='Request body must be a JSON object like {"arguments": {...}}.',
        )

    if "arguments" in payload:
        arguments = payload["arguments"]
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise HTTPException(status_code=400, detail='"arguments" must be a JSON object.')
    else:
        # Forgiving mode: a bare {"city": "Dhaka"} body is treated as arguments.
        arguments = payload

    result = _call_tool(name, arguments)
    return JSONResponse(
        content={
            "tool": name,
            "arguments": arguments,
            "result": result,
            "request_id": getattr(request.state, "request_id", None),
        }
    )


# Convenience GET wrappers (read-only, no API key, no rate limit) -------------

@app.get("/api/weather", tags=["convenience"])
async def weather(city: str = "Dhaka", lang: str | None = None) -> dict[str, Any]:
    arguments: dict[str, Any] = {}
    _pick_argument("get_weather", ["city", "location", "district", "area", "name"], city, arguments)
    _add_lang("get_weather", lang, arguments)
    result = _call_tool("get_weather", arguments)
    return {"tool": "get_weather", "arguments": arguments, "result": result}


@app.get("/api/traffic", tags=["convenience"])
async def traffic(area: str = "Mirpur-10", lang: str | None = None) -> dict[str, Any]:
    arguments: dict[str, Any] = {}
    _pick_argument("get_traffic", ["area", "location", "zone", "name", "city"], area, arguments)
    _add_lang("get_traffic", lang, arguments)
    result = _call_tool("get_traffic", arguments)
    return {"tool": "get_traffic", "arguments": arguments, "result": result}


@app.get("/api/district", tags=["convenience"])
async def district(q: str = "Dhaka", lang: str | None = None) -> dict[str, Any]:
    arguments: dict[str, Any] = {}
    _pick_argument("search_district", ["query", "q", "name", "district"], q, arguments)
    _add_lang("search_district", lang, arguments)
    return {
        "tool": "search_district",
        "arguments": arguments,
        "result": _call_tool("search_district", arguments),
    }


@app.get("/api/emergency", tags=["convenience"])
async def emergency(lang: str | None = None) -> dict[str, Any]:
    arguments: dict[str, Any] = {}
    _add_lang("get_emergency_numbers", lang, arguments)
    return {
        "tool": "get_emergency_numbers",
        "arguments": arguments,
        "result": _call_tool("get_emergency_numbers", arguments),
    }




# ---------------------------------------------------------------------------
# Remote MCP transport (JSON-RPC 2.0 over HTTP + SSE basics)
# ---------------------------------------------------------------------------

def _check_mcp_auth(request: Request) -> None:
    """Optional API key for remote MCP: X-API-Key or Authorization: Bearer."""
    expected = os.environ.get("BD_CIVIC_API_KEY", "").strip()
    if not expected:
        return
    provided = request.headers.get("x-api-key", "")
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        provided = provided or auth[7:].strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API key (X-API-Key or Authorization: Bearer).",
        )


@app.post("/mcp", tags=["mcp"])
async def mcp_post(request: Request):
    """Remote MCP endpoint: single JSON-RPC message or a batch list.

    Notifications (no id) return 202 with no body, per streamable-HTTP MCP.
    This is code-ready hosting support; no public instance is claimed.
    """
    _check_mcp_auth(request)
    _check_rate_limit(request)
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Body must be JSON-RPC 2.0 JSON.") from exc
    from bd_civic_mcp.server import handle_message

    if isinstance(payload, list):
        responses = [r for r in (handle_message(m) for m in payload) if r is not None]
        if not responses:
            return Response(status_code=202)
        return JSONResponse(content=responses)
    response = handle_message(payload)
    if response is None:
        return Response(status_code=202)
    return JSONResponse(content=response)


@app.get("/mcp", tags=["mcp"])
async def mcp_sse(request: Request):
    """Server-Sent Events stream: endpoint announcement + keepalives."""
    _check_mcp_auth(request)

    async def event_stream():
        import asyncio
        import json as _json

        yield (
            "event: endpoint\n"
            f"data: {_json.dumps({'endpoint': '/mcp', 'transport': 'streamable-http'})}\n\n"
        )
        yield "event: message\ndata: " + _json.dumps(
            {"jsonrpc": "2.0", "method": "notifications/ready",
             "params": {"service": SERVICE_NAME}}
        ) + "\n\n"
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(25)
            yield ": keepalive\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Alerts API
# ---------------------------------------------------------------------------

@app.get("/api/alerts/subscriptions", tags=["alerts"])
async def alerts_list() -> dict[str, Any]:
    from bd_civic_mcp.alerts import list_subscriptions

    subs = list_subscriptions()
    return {"count": len(subs), "subscriptions": subs}


@app.post("/api/alerts/subscriptions", tags=["alerts"])
async def alerts_create(request: Request) -> JSONResponse:
    _check_api_key(request)
    _check_rate_limit(request)
    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.")
    from bd_civic_mcp.alerts import create_subscription

    try:
        sub = create_subscription(
            metric=str(payload.get("metric", "")),
            place=str(payload.get("place", "")),
            threshold=float(payload.get("threshold")),
            operator=str(payload.get("operator", ">=")),
            channel=str(payload.get("channel", "none")),
            target=str(payload.get("target", "")),
            lang=str(payload.get("lang", "en")),
        )
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(status_code=201, content={"subscription": sub})


@app.post("/api/alerts/check", tags=["alerts"])
async def alerts_check(request: Request) -> dict[str, Any]:
    _check_api_key(request)
    _check_rate_limit(request)
    raw = await request.body()
    payload: Any = {}
    if raw.strip():
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Request body must be valid JSON.") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object.")
    from bd_civic_mcp.alerts import check_alerts

    try:
        return check_alerts(
            deliver=bool(payload.get("deliver", False)),
            rules=payload.get("rules"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Dashboard static files (mounted last so /api/* routes win)
# ---------------------------------------------------------------------------

def _find_dashboard_dir() -> Path | None:
    candidates: list[Path] = []
    env_dir = os.environ.get("DASHBOARD_DIR", "").strip()
    if env_dir:
        env_path = Path(env_dir).expanduser()
        candidates.append(env_path if env_path.is_absolute() else Path.cwd() / env_path)
    here = Path(__file__).resolve()
    candidates += [
        here.parents[2] / "dashboard",  # repo checkout: src/bd_civic_mcp/api.py -> <repo>/dashboard
        here.parents[1] / "dashboard",  # flat layout fallback
        Path.cwd() / "dashboard",  # Render / Docker WORKDIR = repo root or /app
        Path("/app/dashboard"),  # Docker image layout
    ]
    for candidate in candidates:
        try:
            if (candidate / "index.html").is_file():
                return candidate.resolve()
        except OSError:
            continue
    return None


_DASHBOARD_DIR = _find_dashboard_dir()

if _DASHBOARD_DIR is not None:
    app.mount("/", StaticFiles(directory=str(_DASHBOARD_DIR), html=True), name="dashboard")
    logger.info("Serving dashboard from %s", _DASHBOARD_DIR)
else:

    @app.get("/", tags=["meta"])
    async def root() -> dict[str, Any]:
        return {
            "service": SERVICE_NAME,
            "status": "ok",
            "dashboard": "not found (set DASHBOARD_DIR or run from the repo root)",
            "endpoints": ["/healthz", "/api/health", "/api/tools", "/api/docs"],
        }
