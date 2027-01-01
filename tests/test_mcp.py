"""MCP JSON-RPC protocol tests: in-process handler, stdio loop, subprocess."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from bd_civic_mcp import tools
from bd_civic_mcp.http_client import FetchError
from bd_civic_mcp.server import handle_message, serve


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def offline(url, **kwargs):
        raise FetchError("offline in tests")
    monkeypatch.setattr(tools, "fetch_json", offline)


def rpc(method, params=None, request_id=1):
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return handle_message(message)


def test_initialize_echoes_protocol_version():
    response = rpc("initialize", {"protocolVersion": "2024-11-05",
                                  "capabilities": {}, "clientInfo": {"name": "t"}})
    result = response["result"]
    assert result["protocolVersion"] == "2024-11-05"
    assert result["serverInfo"]["name"] == "bd-civic-mcp"
    assert result["serverInfo"]["version"]
    assert "tools" in result["capabilities"]


def test_initialize_default_protocol_version():
    assert rpc("initialize", {})["result"]["protocolVersion"] == "2024-11-05"


def test_notifications_get_no_response():
    assert handle_message(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_ping():
    assert rpc("ping")["result"] == {}


def test_tools_list():
    tools_list = rpc("tools/list")["result"]["tools"]
    assert len(tools_list) == 12
    assert all("inputSchema" in tool for tool in tools_list)


def test_tools_call_success_structured_content():
    response = rpc("tools/call", {"name": "get_traffic",
                                  "arguments": {"area": "Farmgate"}})
    result = response["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["tool"] == "get_traffic"
    text_payload = json.loads(result["content"][0]["text"])
    assert text_payload["data"]["area"] == "Farmgate"


def test_tools_call_unknown_tool_is_error_result():
    response = rpc("tools/call", {"name": "nope", "arguments": {}})
    assert response["result"]["isError"] is True
    assert "Unknown tool" in response["result"]["content"][0]["text"]


def test_tools_call_bad_input_is_error_result():
    response = rpc("tools/call", {"name": "get_weather", "arguments": {}})
    assert response["result"]["isError"] is True


def test_tools_call_invalid_params():
    response = rpc("tools/call", {"arguments": {}})
    assert response["error"]["code"] == -32602
    response = rpc("tools/call", {"name": "get_traffic", "arguments": "x"})
    assert response["error"]["code"] == -32602


def test_unknown_method():
    response = rpc("bogus/method")
    assert response["error"]["code"] == -32601


def test_invalid_request():
    assert handle_message({"hello": "world"})["error"]["code"] == -32600
    assert handle_message("not a dict")["error"]["code"] == -32600


def test_serve_stdio_loop_and_parse_error():
    stdin = io.StringIO(
        '{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
        "this is not json\n"
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
    )
    stdout = io.StringIO()
    assert serve(stdin, stdout) == 0
    lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert len(lines) == 3  # ping, parse error, tools/list (notification silent)
    assert lines[0]["id"] == 1
    assert lines[1]["error"]["code"] == -32700
    assert len(lines[2]["result"]["tools"]) == 12


def test_subprocess_python_dash_m():
    src = Path(__file__).resolve().parents[1] / "src"
    env = {**os.environ, "PYTHONPATH": str(src), "BD_CIVIC_OFFLINE": "1"}
    requests = "\n".join([
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                    "params": {"name": "get_emergency_numbers",
                               "arguments": {"category": "police"}}}),
    ]) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "bd_civic_mcp"],
        input=requests, capture_output=True, text=True, env=env, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in responses] == [1, 2, 3]
    assert responses[0]["result"]["serverInfo"]["name"] == "bd-civic-mcp"
    assert len(responses[1]["result"]["tools"]) == 12
    numbers = responses[2]["result"]["structuredContent"]["data"]["numbers"]
    assert any(entry["number"] == "999" for entry in numbers)
