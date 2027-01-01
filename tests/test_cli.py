"""CLI smoke tests via bd_civic_mcp.cli.main (network mocked offline)."""

import json

import pytest

from bd_civic_mcp import tools
from bd_civic_mcp.cli import main
from bd_civic_mcp.http_client import FetchError


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def offline(url, **kwargs):
        raise FetchError("offline in tests")
    monkeypatch.setattr(tools, "fetch_json", offline)


def test_tools_command(capsys):
    assert main(["tools"]) == 0
    out = capsys.readouterr().out
    assert "get_weather" in out
    assert "get_market_prices" in out


def test_traffic_json(capsys):
    assert main(["traffic", "Farmgate", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tool"] == "get_traffic"
    assert payload["data"]["area"] == "Farmgate"


def test_weather_human_offline(capsys):
    assert main(["weather", "Dhaka", "--lang", "banglish"]) == 0
    out = capsys.readouterr().out
    assert "Dhaka" in out
    assert "estimate" in out


def test_route_and_district_and_emergency(capsys):
    assert main(["route", "Uttara", "Motijheel"]) == 0
    assert "Uttara" in capsys.readouterr().out
    assert main(["district", "Cox's", "Bazar"]) == 0
    assert "Cox's Bazar" in capsys.readouterr().out
    assert main(["emergency", "fire"]) == 0
    assert "999" in capsys.readouterr().out


def test_prayer_and_prices_and_bus(capsys):
    assert main(["prayer", "Dhaka", "--date", "2027-01-01", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload["data"]["times"]) == {
        "Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha"}
    assert main(["prices", "egg"]) == 0
    assert "egg" in capsys.readouterr().out
    assert main(["bus", "--from", "Uttara", "--to", "Motijheel"]) == 0
    assert "route" in capsys.readouterr().out.lower()


def test_invalid_input_exit_code(capsys):
    assert main(["traffic", "Atlantis"]) == 2
    assert "error:" in capsys.readouterr().err
    assert main(["exam", "BCS"]) == 2


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    assert "bd-civic" in capsys.readouterr().out
