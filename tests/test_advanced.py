"""Advanced suite tests: Smart Agent tools, provenance, remote MCP.

All network access is mocked or forced offline; no test touches the internet.
"""

from __future__ import annotations

import pytest

from bd_civic_mcp import tools
from bd_civic_mcp.tools import call_tool, list_tools


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("BD_CIVIC_OFFLINE", "1")


def test_tool_count_and_smart_tools_registered():
    names = [t["name"] for t in list_tools()]
    assert len(names) == 19
    for name in (
        "plan_my_day", "is_safe_to_travel", "farmer_advisory",
        "exam_day_assistant", "check_alerts", "subscribe_alert",
        "list_alert_subscriptions",
    ):
        assert name in names


def test_every_result_has_provenance():
    result = call_tool("get_traffic", {"area": "Farmgate"})
    prov = result["provenance"]
    assert prov["source"] == result["source"]
    assert prov["fetched_at"]
    assert 0 <= prov["confidence"] <= 1
    assert prov["is_live"] is False  # simulated traffic
    assert prov["is_estimate"] is True


def test_plan_my_day_banglish():
    result = call_tool("plan_my_day", {"city": "Dhaka", "lang": "banglish"})
    data = result["data"]
    assert data["city"] == "Dhaka"
    assert 0 <= data["overall_risk_score_0_100"] <= 100
    assert data["recommendations"]
    assert data["prayer_times"]["Fajr"]
    assert "day plan" in result["summary"]


def test_is_safe_to_travel_verdict():
    result = call_tool(
        "is_safe_to_travel", {"from_city": "Dhaka", "to_city": "Sylhet"}
    )
    assert result["data"]["verdict"] in ("safe", "caution", "avoid")
    assert result["data"]["emergency_number"] == "999"
    assert result["data"]["factors"]


def test_farmer_advisory_rice():
    result = call_tool(
        "farmer_advisory", {"district": "Rangpur", "crop": "rice", "lang": "bn"}
    )
    assert result["data"]["recommended_actions"]
    assert result["data"]["sample_market_prices"]


def test_exam_day_assistant():
    result = call_tool("exam_day_assistant", {"exam": "SSC", "city": "Dhaka"})
    assert result["data"]["leave_early_minutes"] >= 30
    assert any("Admit card" in item for item in result["data"]["checklist"])


def test_flood_risk_river_discharge_mocked(monkeypatch):
    def fake_fetch(url, **kwargs):
        if "flood-api" in url:
            return {"daily": {"river_discharge": [100.0, 120.0, 150.0]}}
        return {"daily": {"precipitation_sum": [10.0, 20.0, 30.0]}}

    monkeypatch.setattr(tools, "fetch_json", fake_fetch)
    result = call_tool("get_flood_risk", {"district": "Sunamganj"})
    discharge = result["data"]["river_discharge"]
    assert discharge["today_m3_s"] == 100.0
    assert discharge["max_next_7_days_m3_s"] == 150.0
    assert discharge["trend"] == "rising"
    assert "Flood API" in result["source"]


def test_weather_sunrise_sunset_mocked(monkeypatch):
    def fake_fetch(url, **kwargs):
        return {
            "current": {
                "temperature_2m": 30, "apparent_temperature": 33,
                "relative_humidity_2m": 70, "precipitation": 0,
                "weather_code": 1, "wind_speed_10m": 10,
                "time": "2027-01-02T13:00",
            },
            "daily": {
                "time": ["2027-01-02"],
                "temperature_2m_max": [31], "temperature_2m_min": [20],
                "precipitation_probability_max": [10],
                "precipitation_sum": [0],
                "sunrise": ["2027-01-02T06:42"],
                "sunset": ["2027-01-02T17:31"],
            },
        }

    monkeypatch.setattr(tools, "fetch_json", fake_fetch)
    result = call_tool("get_weather", {"city": "Dhaka"})
    assert result["data"]["forecast"][0]["sunrise"].endswith("06:42")
    assert result["provenance"]["is_live"] is True
    assert result["provenance"]["confidence"] >= 0.85


# ---------------------------------------------------------------------------
# Remote MCP over HTTP
# ---------------------------------------------------------------------------

@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    monkeypatch.setenv("BD_CIVIC_ALERTS_DB", str(tmp_path / "alerts.db"))
    from fastapi.testclient import TestClient

    from bd_civic_mcp.api import app

    return TestClient(app)


def test_remote_mcp_initialize_and_tools_list(api_client):
    resp = api_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert resp.status_code == 200
    assert resp.json()["result"]["serverInfo"]["name"] == "bd-civic-mcp"

    resp = api_client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    )
    assert len(resp.json()["result"]["tools"]) == 19


def test_remote_mcp_tools_call_and_notification(api_client):
    resp = api_client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "plan_my_day", "arguments": {"city": "Dhaka"}},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["result"]["isError"] is False

    resp = api_client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}
    )
    assert resp.status_code == 202


def test_remote_mcp_batch(api_client):
    resp = api_client.post(
        "/mcp",
        json=[
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ],
    )
    assert resp.status_code == 200
    assert len(resp.json()) == 2


def test_remote_mcp_api_key_auth(api_client, monkeypatch):
    monkeypatch.setenv("BD_CIVIC_API_KEY", "secret-test-key")
    resp = api_client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}
    )
    assert resp.status_code == 401
    resp = api_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
        headers={"Authorization": "Bearer secret-test-key"},
    )
    assert resp.status_code == 200


def test_remote_mcp_sse_endpoint_event(api_client):
    with api_client.stream("GET", "/mcp") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        first = next(resp.iter_lines())
        assert "endpoint" in first


def test_alerts_api_roundtrip(api_client):
    resp = api_client.post(
        "/api/alerts/subscriptions",
        json={"metric": "aqi", "place": "Dhaka", "threshold": 100,
              "channel": "none"},
    )
    assert resp.status_code == 201
    resp = api_client.get("/api/alerts/subscriptions")
    assert resp.json()["count"] == 1
    resp = api_client.post("/api/alerts/check", json={"deliver": False})
    assert resp.status_code == 200
    assert resp.json()["checked"] == 1
