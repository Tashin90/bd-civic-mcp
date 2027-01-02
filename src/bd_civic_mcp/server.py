"""MCP server over stdio: newline-delimited JSON-RPC 2.0, stdlib only.

Implements the subset of the Model Context Protocol (2024-11-05) that
tool-only servers need: ``initialize``, ``notifications/initialized``,
``ping``, ``tools/list`` and ``tools/call`` (plus empty
``resources/list``/``prompts/list`` for client compatibility).

Run with ``bd-civic-mcp``, ``bd-civic serve`` or ``python -m bd_civic_mcp``.
Logs, if any, must go to stderr - stdout is the protocol channel.
"""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from . import __version__
from .tools import call_tool, list_tools

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "bd-civic-mcp"

# JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


def _result(request_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def handle_message(message: Any) -> dict | None:
    """Handle one decoded JSON-RPC message; return a response or None.

    Notifications (messages without an ``id``) never get a response.
    """
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        request_id = message.get("id") if isinstance(message, dict) else None
        return _error(request_id, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")

    method = message.get("method")
    request_id = message.get("id")
    is_notification = "id" not in message
    params = message.get("params") or {}

    if not isinstance(method, str):
        if is_notification:
            return None
        return _error(request_id, INVALID_REQUEST, "Missing method")

    if is_notification:
        # e.g. notifications/initialized, notifications/cancelled: no reply.
        return None

    if not isinstance(params, dict):
        return _error(request_id, INVALID_PARAMS, "params must be an object")

    if method == "initialize":
        client_version = params.get("protocolVersion")
        return _result(
            request_id,
            {
                "protocolVersion": client_version or PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
                "instructions": (
                    "Bangladesh civic/public data tools: weather, air quality, "
                    "load-shedding risk, Dhaka traffic/routes, flood risk, "
                    "prayer times, exams, districts, emergency numbers, bus "
                    "routes, market prices, Smart Agent decision tools "
                    "(plan_my_day, is_safe_to_travel, farmer_advisory, "
                    "exam_day_assistant) and local alert subscriptions. "
                    "Every result carries provenance (source, fetched_at, "
                    "confidence, is_live/is_estimate); results labelled "
                    "estimate/simulated/sample are not official or live "
                    "data - pass that caveat on to the user."
                ),
            },
        )
    if method == "ping":
        return _result(request_id, {})
    if method == "tools/list":
        return _result(request_id, {"tools": list_tools()})
    if method == "resources/list":
        return _result(request_id, {"resources": []})
    if method == "prompts/list":
        return _result(request_id, {"prompts": []})
    if method == "tools/call":
        return _handle_tools_call(request_id, params)
    return _error(request_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def _handle_tools_call(request_id: Any, params: dict) -> dict:
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(name, str) or not name:
        return _error(request_id, INVALID_PARAMS, "tools/call requires a tool 'name'")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return _error(request_id, INVALID_PARAMS, "'arguments' must be an object")
    try:
        result = call_tool(name, arguments)
    except ValueError as exc:
        # MCP convention: tool-level errors are results with isError=true,
        # so the model can see and recover from them.
        return _result(
            request_id,
            {
                "content": [{"type": "text", "text": f"Error: {exc}"}],
                "isError": True,
            },
        )
    except Exception as exc:  # pragma: no cover - defensive
        print(f"bd-civic-mcp: internal error in {name}: {exc}", file=sys.stderr)
        return _error(request_id, INTERNAL_ERROR, f"Internal error: {exc}")
    return _result(
        request_id,
        {
            "content": [
                {"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}
            ],
            "structuredContent": result,
            "isError": False,
        },
    )


def serve(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Read newline-delimited JSON-RPC from stdin, write responses to stdout."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response: dict | None = _error(None, PARSE_ERROR, f"Parse error: {exc}")
        else:
            response = handle_message(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


def main() -> int:
    """Console entry point: ``bd-civic-mcp``."""
    try:
        return serve()
    except KeyboardInterrupt:  # pragma: no cover
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
