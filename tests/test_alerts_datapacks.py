"""Alerts + data-pack tests. Network is always mocked; everything offline.

Handlers run with BD_CIVIC_OFFLINE=1 (seasonal-estimate fallbacks) or with
monkeypatched tool handlers; delivery is tested by monkeypatching
``alerts.post_json``. Databases and pack dirs live in tmp_path.
"""

import copy
import json
import re
from pathlib import Path

import pytest

from bd_civic_mcp import alerts, datapacks, tools

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "data-packs"


@pytest.fixture(autouse=True)
def offline_env(monkeypatch):
    monkeypatch.setenv("BD_CIVIC_OFFLINE", "1")
    monkeypatch.delenv("BD_CIVIC_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("BD_CIVIC_DATA_PACKS", raising=False)
    monkeypatch.delenv("BD_CIVIC_ALERTS_DB", raising=False)


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "alerts.db"


# ---------------------------------------------------------------------------
# Alerts: CRUD + validation
# ---------------------------------------------------------------------------

def test_create_list_delete_subscription(db):
    sub = alerts.create_subscription(
        "flood_risk", "Sunamganj", 70, channel="telegram",
        target="123456789", lang="banglish", db_path=db,
    )
    assert sub["id"] == 1
    assert sub["enabled"] is True
    assert sub["threshold"] == 70.0
    assert sub["operator"] == ">="
    assert sub["created_at"]
    assert sub["last_checked_at"] is None

    listed = alerts.list_subscriptions(db)
    assert [s["id"] for s in listed] == [1]

    assert alerts.delete_subscription(1, db_path=db) is True
    assert alerts.delete_subscription(1, db_path=db) is False
    assert alerts.list_subscriptions(db) == []


def test_set_enabled_and_enabled_only_filter(db):
    a = alerts.create_subscription("aqi", "Dhaka", 200, channel="none", db_path=db)
    alerts.create_subscription("aqi", "Khulna", 150, channel="none", db_path=db)
    updated = alerts.set_enabled(a["id"], False, db_path=db)
    assert updated["enabled"] is False
    assert alerts.set_enabled(9999, True, db_path=db) is None
    enabled = alerts.list_subscriptions(db, enabled_only=True)
    assert [s["place"] for s in enabled] == ["Khulna"]


def test_db_path_from_env(monkeypatch, tmp_path):
    env_db = tmp_path / "env-alerts.db"
    monkeypatch.setenv("BD_CIVIC_ALERTS_DB", str(env_db))
    alerts.create_subscription("aqi", "Dhaka", 200, channel="none")
    assert env_db.exists()
    assert len(alerts.list_subscriptions()) == 1


@pytest.mark.parametrize("kwargs,match", [
    ({"metric": "rainfall", "place": "Dhaka", "threshold": 1}, "metric must be one of"),
    ({"metric": "aqi", "place": "  ", "threshold": 1}, "'place' is required"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": "high"}, "'threshold' must be a number"),
    ({"metric": "flood_risk", "place": "Dhaka", "threshold": 101}, "between 0 and 100"),
    ({"metric": "traffic_congestion", "place": "Farmgate", "threshold": 2},
     "between 0 and 1"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": 1, "operator": "=>"},
     "operator must be one of"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": 1, "channel": "sms"},
     "channel must be one of"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": 1, "channel": "webhook",
      "target": "ftp://example.com"}, "http\\(s\\) URL"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": 1, "channel": "telegram"},
     "chat_id"),
    ({"metric": "aqi", "place": "Dhaka", "threshold": 1, "channel": "none",
      "lang": "fr"}, "lang must be one of"),
])
def test_create_subscription_validation(db, kwargs, match):
    with pytest.raises(ValueError, match=match):
        alerts.create_subscription(db_path=db, **kwargs)


# ---------------------------------------------------------------------------
# Alerts: evaluation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("metric,place,threshold,operator", [
    ("flood_risk", "Sunamganj", 0, ">="),
    ("load_shedding_risk", "Dhaka", 0, ">="),
    ("aqi", "Dhaka", 0, ">="),
    ("temperature_c", "Dhaka", 60, "<="),
    ("traffic_congestion", "Farmgate", 0, ">="),
])
def test_evaluate_each_metric_offline(metric, place, threshold, operator):
    result = alerts.evaluate_rule({
        "metric": metric, "place": place,
        "threshold": threshold, "operator": operator,
    })
    for key in ("metric", "place", "value", "threshold", "operator",
                "triggered", "summary", "source_labels"):
        assert key in result
    assert result["triggered"] is True
    assert isinstance(result["value"], float)
    # Offline/modelled values must keep their honesty labels.
    assert result["source_labels"]
    assert set(result["source_labels"]) & {"estimate", "simulated"}


def test_evaluate_not_triggered_and_operators(monkeypatch):
    def fake_weather(args):
        return {"tool": "get_weather", "lang": "en", "summary": "Dhaka: 35°C.",
                "data": {"temperature_c": 35.0}, "source": "stub",
                "labels": [], "disclaimer": ""}

    monkeypatch.setattr(tools, "get_weather", fake_weather)
    hot = {"metric": "temperature_c", "place": "Dhaka"}
    assert alerts.evaluate_rule({**hot, "threshold": 36})["triggered"] is False
    assert alerts.evaluate_rule({**hot, "threshold": 35})["triggered"] is True
    assert alerts.evaluate_rule(
        {**hot, "threshold": 35, "operator": ">"})["triggered"] is False
    assert alerts.evaluate_rule(
        {**hot, "threshold": 35, "operator": "=="})["triggered"] is True
    assert alerts.evaluate_rule(
        {**hot, "threshold": 30, "operator": "<"})["triggered"] is False


def test_evaluate_invalid_rule_and_unknown_place():
    with pytest.raises(ValueError, match="metric must be one of"):
        alerts.evaluate_rule({"metric": "nope", "place": "Dhaka", "threshold": 1})
    with pytest.raises(ValueError, match="Unknown district"):
        alerts.evaluate_rule(
            {"metric": "flood_risk", "place": "Atlantis", "threshold": 1})
    with pytest.raises(ValueError, match="must be an object"):
        alerts.evaluate_rule("aqi Dhaka 200")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Alerts: check + delivery
# ---------------------------------------------------------------------------

def test_check_alerts_updates_timestamps_and_skips_disabled(db):
    triggered = alerts.create_subscription(
        "aqi", "Dhaka", 0, channel="none", db_path=db)
    quiet = alerts.create_subscription(
        "aqi", "Dhaka", 1000, channel="none", db_path=db)
    disabled = alerts.create_subscription(
        "aqi", "Dhaka", 0, channel="none", db_path=db)
    alerts.set_enabled(disabled["id"], False, db_path=db)

    report = alerts.check_alerts(db_path=db)
    assert report["checked"] == 2
    assert report["triggered_count"] == 1
    assert report["deliveries"] == []  # deliver=False

    by_id = {s["id"]: s for s in alerts.list_subscriptions(db)}
    assert by_id[triggered["id"]]["last_checked_at"]
    assert by_id[triggered["id"]]["last_triggered_at"]
    assert by_id[quiet["id"]]["last_checked_at"]
    assert by_id[quiet["id"]]["last_triggered_at"] is None
    assert by_id[disabled["id"]]["last_checked_at"] is None


def test_check_alerts_inline_rules_do_not_touch_db(tmp_path):
    db = tmp_path / "never-created.db"
    report = alerts.check_alerts(
        db_path=db,
        rules=[{"metric": "aqi", "place": "Dhaka", "threshold": 0}],
    )
    assert report["checked"] == 1
    assert report["triggered_count"] == 1
    assert not db.exists()


def test_check_alerts_captures_per_rule_errors(db):
    alerts.create_subscription(
        "flood_risk", "Atlantis", 10, channel="none", db_path=db)
    alerts.create_subscription("aqi", "Dhaka", 0, channel="none", db_path=db)
    report = alerts.check_alerts(db_path=db)
    assert report["checked"] == 2
    assert report["triggered_count"] == 1
    failed = [r for r in report["results"] if "error" in r]
    assert len(failed) == 1
    assert failed[0]["value"] is None
    assert failed[0]["triggered"] is False


def test_webhook_delivery_mocked(db, monkeypatch):
    calls = []

    def fake_post(url, payload, timeout=8.0):
        calls.append((url, payload))
        return 200

    monkeypatch.setattr(alerts, "post_json", fake_post)
    alerts.create_subscription(
        "aqi", "Dhaka", 0, channel="webhook",
        target="https://example.com/hooks/bd-civic", db_path=db)
    report = alerts.check_alerts(deliver=True, db_path=db)

    assert len(calls) == 1
    url, payload = calls[0]
    assert url == "https://example.com/hooks/bd-civic"
    assert payload["event"] == "bd_civic_alert"
    assert payload["metric"] == "aqi"
    assert payload["triggered"] is True
    assert "estimate" in payload["source_labels"]
    delivery = report["deliveries"][0]
    assert delivery["status"] == "delivered"
    assert delivery["status_code"] == 200
    assert report["results"][0]["delivery"] is delivery


def test_webhook_delivery_failure_is_captured(monkeypatch):
    def boom(url, payload, timeout=8.0):
        raise OSError("connection refused")

    monkeypatch.setattr(alerts, "post_json", boom)
    alert = alerts.evaluate_rule({
        "metric": "aqi", "place": "Dhaka", "threshold": 0,
        "channel": "webhook", "target": "https://example.com/hook",
    })
    outcome = alerts.deliver_alert(alert)  # must not raise
    assert outcome["status"] == "failed"
    assert "connection refused" in outcome["error"]


def test_telegram_payload_ready_without_token(monkeypatch):
    def must_not_send(url, payload, timeout=8.0):  # pragma: no cover
        raise AssertionError("post_json called without a token")

    monkeypatch.setattr(alerts, "post_json", must_not_send)
    alert = alerts.evaluate_rule({
        "metric": "flood_risk", "place": "Sunamganj", "threshold": 0,
        "channel": "telegram", "target": "123456789",
    })
    outcome = alerts.deliver_alert(alert)
    assert outcome["status"] == "telegram_payload_ready"
    payload = outcome["payload"]
    assert payload["chat_id"] == "123456789"
    assert payload["parse_mode"] == "HTML"
    assert "BD Civic alert" in payload["text"]
    assert "estimate" in payload["text"]  # honesty labels travel with it


def test_telegram_delivery_with_env_token(monkeypatch):
    monkeypatch.setenv("BD_CIVIC_TELEGRAM_BOT_TOKEN", "TESTTOKEN-not-real")
    calls = []

    def fake_post(url, payload, timeout=8.0):
        calls.append((url, payload))
        return 200

    monkeypatch.setattr(alerts, "post_json", fake_post)
    alert = alerts.evaluate_rule({
        "metric": "aqi", "place": "Dhaka", "threshold": 0,
        "channel": "telegram", "target": "-100123",
    })
    outcome = alerts.deliver_alert(alert)
    assert outcome["status"] == "delivered"
    url, payload = calls[0]
    assert url == "https://api.telegram.org/botTESTTOKEN-not-real/sendMessage"
    assert payload["chat_id"] == "-100123"
    # The token must never leak into the returned outcome.
    assert "TESTTOKEN-not-real" not in json.dumps(outcome)


def test_telegram_delivery_failure_redacts_token(monkeypatch):
    monkeypatch.setenv("BD_CIVIC_TELEGRAM_BOT_TOKEN", "TESTTOKEN-not-real")

    def boom(url, payload, timeout=8.0):
        raise OSError(f"failed POST {url}")

    monkeypatch.setattr(alerts, "post_json", boom)
    alert = alerts.evaluate_rule({
        "metric": "aqi", "place": "Dhaka", "threshold": 0,
        "channel": "telegram", "target": "42",
    })
    outcome = alerts.deliver_alert(alert)
    assert outcome["status"] == "failed"
    assert "TESTTOKEN-not-real" not in json.dumps(outcome)


def test_deliver_none_channel_and_bad_channel():
    alert = alerts.evaluate_rule(
        {"metric": "aqi", "place": "Dhaka", "threshold": 0})
    assert alerts.deliver_alert(alert)["status"] == "skipped"
    bad = {**alert, "channel": "pigeon", "target": "roof"}
    assert alerts.deliver_alert(bad)["status"] == "failed"


# ---------------------------------------------------------------------------
# Data packs: validation
# ---------------------------------------------------------------------------

VALID_PACK = {
    "name": "test-pack",
    "version": "1.0.0",
    "description": "A valid pack.",
    "districts": [{"name": "Sylhet", "division": "Sylhet",
                   "population_approx": 3857000, "area_km2_approx": 3490,
                   "known_for": "Tea gardens"}],
    "bus_routes": [{"route": "Local 1", "from": "A", "to": "B", "via": ["C"]}],
    "market_prices": [{"item": "egg", "unit": "piece", "typical_bdt": 12,
                       "price_bdt_min": 10, "price_bdt_max": 15,
                       "aliases": ["dim"]}],
    "emergency_numbers": [{"name": "National Emergency", "number": "999",
                           "categories": ["emergency"]}],
    "custom_tools": [{"name": "my_local_tool", "description": "Does a thing.",
                      "summary": "Thing done.", "data": {"ok": True}}],
}


def test_validate_pack_accepts_valid_pack():
    assert datapacks.validate_pack(VALID_PACK) == []
    assert datapacks.validate_pack(
        VALID_PACK, reserved_names=["get_weather", "get_traffic"]) == []


@pytest.mark.parametrize("mutate,match", [
    (lambda p: p.pop("name"), "'name' is required"),
    (lambda p: p.pop("version"), "'version' is required"),
    (lambda p: p.update({"bus_route": []}), "unknown top-level key"),
    (lambda p: p["districts"][0].update({"population_approx": -5}),
     "population_approx.*positive"),
    (lambda p: p["bus_routes"][0].update({"via": "C"}), "'via' must be a list"),
    (lambda p: p["market_prices"][0].update({"typical_bdt": 99}),
     "typical_bdt must be between"),
    (lambda p: p["market_prices"][0].update(
        {"price_bdt_min": 20, "price_bdt_max": 15, "typical_bdt": 17}),
     "price_bdt_min must be <="),
    (lambda p: p["emergency_numbers"][0].update({"number": ""}),
     "'number' is required"),
    (lambda p: p["custom_tools"][0].update({"name": "Bad-Name"}),
     "custom tool 'name' must match"),
    (lambda p: p["custom_tools"][0].update({"name": "ab"}),
     "custom tool 'name' must match"),
    (lambda p: p["custom_tools"][0].update({"data": [1, 2]}),
     "'data' is required"),
    (lambda p: p.update({"districts": {"name": "x"}}),
     "'districts' must be a list"),
])
def test_validate_pack_rejects_bad_packs(mutate, match):
    pack = copy.deepcopy(VALID_PACK)
    mutate(pack)
    errors = datapacks.validate_pack(pack)
    assert errors, "expected validation errors"
    assert any(re.search(match, e) for e in errors), \
        f"no error matched {match!r}: {errors}"


def test_validate_pack_reserved_and_duplicate_tool_names():
    errors = datapacks.validate_pack(
        VALID_PACK, reserved_names=["my_local_tool"])
    assert any("collides with a reserved" in e for e in errors)

    pack = copy.deepcopy(VALID_PACK)
    pack["custom_tools"].append(dict(pack["custom_tools"][0]))
    errors = datapacks.validate_pack(pack)
    assert any("duplicate custom tool name" in e for e in errors)

    assert datapacks.validate_pack("not a pack")  # non-dict -> errors
    assert datapacks.validate_pack(None)


# ---------------------------------------------------------------------------
# Data packs: loading / merging
# ---------------------------------------------------------------------------

def write_pack(directory, filename, pack):
    path = directory / filename
    path.write_text(json.dumps(pack), encoding="utf-8")
    return path


def test_load_packs_merges_and_tags_provenance(tmp_path):
    write_pack(tmp_path, "a.json", VALID_PACK)
    other = {"name": "second-pack", "version": "0.2",
             "bus_routes": [{"route": "Local 2", "from": "X", "to": "Y",
                             "via": []}],
             "emergency_numbers": [{"name": "Fire", "number": 16163,
                                    "categories": ["fire"]}]}
    write_pack(tmp_path, "b.json", other)
    (tmp_path / "ignore.txt").write_text("not a pack")

    result = datapacks.load_packs(tmp_path)
    assert result["errors"] == []
    assert [p["name"] for p in result["packs"]] == ["test-pack", "second-pack"]
    assert result["packs"][0]["counts"]["custom_tools"] == 1
    assert len(result["bus_routes"]) == 2
    assert {r["pack"] for r in result["bus_routes"]} == {
        "test-pack", "second-pack"}
    # Integer emergency numbers are coerced to strings when merging.
    numbers = {e["number"] for e in result["emergency_numbers"]}
    assert numbers == {"999", "16163"}
    assert datapacks.list_packs(tmp_path) == result["packs"]


def test_load_packs_reports_bad_files_without_raising(tmp_path):
    write_pack(tmp_path, "good.json", VALID_PACK)
    (tmp_path / "broken.json").write_text("{not json")
    write_pack(tmp_path, "invalid.json", {"name": "no-version"})
    result = datapacks.load_packs(tmp_path)
    assert [p["name"] for p in result["packs"]] == ["test-pack"]
    error_files = {e["file"] for e in result["errors"]}
    assert error_files == {"broken.json", "invalid.json"}
    assert all(e["errors"] for e in result["errors"])


def test_load_packs_duplicate_custom_tool_across_packs(tmp_path):
    write_pack(tmp_path, "a.json", VALID_PACK)
    dupe = {"name": "dupe-pack", "version": "1",
            "custom_tools": [{"name": "my_local_tool", "description": "Copy.",
                              "summary": "Copy.", "data": {}}],
            "bus_routes": [{"route": "R", "from": "A", "to": "B", "via": []}]}
    write_pack(tmp_path, "b.json", dupe)
    result = datapacks.load_packs(tmp_path)
    assert len(result["custom_tools"]) == 1
    assert result["custom_tools"][0]["pack"] == "test-pack"
    assert len(result["bus_routes"]) == 2  # rest of dupe pack still loads
    assert any("already provided" in e["errors"][0] for e in result["errors"])


def test_load_packs_reserved_names_reject_pack(tmp_path):
    write_pack(tmp_path, "a.json", VALID_PACK)
    result = datapacks.load_packs(tmp_path, reserved_names=["my_local_tool"])
    assert result["packs"] == []
    assert result["custom_tools"] == []
    assert any("collides" in msg
               for e in result["errors"] for msg in e["errors"])


def test_load_packs_missing_and_unconfigured_dir(tmp_path, monkeypatch):
    missing = datapacks.load_packs(tmp_path / "does-not-exist")
    assert missing["packs"] == []
    assert missing["errors"] and "does not exist" in missing["errors"][0]["errors"][0]

    unconfigured = datapacks.load_packs()  # env cleared by fixture
    assert unconfigured["packs"] == []
    assert unconfigured["errors"] == []
    for section in datapacks.SECTIONS:
        assert unconfigured[section] == []

    write_pack(tmp_path, "a.json", VALID_PACK)
    monkeypatch.setenv("BD_CIVIC_DATA_PACKS", str(tmp_path))
    from_env = datapacks.load_packs()
    assert [p["name"] for p in from_env["packs"]] == ["test-pack"]


def test_example_packs_load_clean_together():
    result = datapacks.load_packs(
        EXAMPLES_DIR, reserved_names=list(tools.TOOLS))
    assert result["errors"] == []
    assert {p["name"] for p in result["packs"]} == {
        "example-dhaka-local", "example-sylhet-local"}
    assert {t["name"] for t in result["custom_tools"]} == {
        "local_rickshaw_fare_guide", "sylhet_local_tips"}
    assert len(result["bus_routes"]) == 2
    assert len(result["market_prices"]) == 2
    assert result["emergency_numbers"][0]["number"] == "999"


# ---------------------------------------------------------------------------
# Data packs: YAML subset parser
# ---------------------------------------------------------------------------

def test_yaml_subset_nested_pack_structure():
    text = """
# a comment
name: yaml-pack
version: "1.0.0"
description: >
  Folded description
  over two lines.
bus_routes:
  - route: Local 9
    from: Mirpur-10
    to: Farmgate
    via:
      - Kazipara
      - Agargaon
market_prices:
  - item: tea
    unit: kg
    typical_bdt: 450.5
    price_bdt_min: 350
    price_bdt_max: 600
    aliases: [tea, cha, "চা # not a comment"]
emergency_numbers:
  - name: National Emergency
    number: "999"
    categories: [emergency]
custom_tools:
  - name: yaml_tool
    description: 'It''s a tool'
    summary: |
      Line one
      Line two
    data:
      ok: true
      count: 3
      nothing: null
      nested:
        deep: [1, 2]
"""
    pack = datapacks.parse_yaml_subset(text)
    assert datapacks.validate_pack(pack) == []
    assert pack["description"] == "Folded description over two lines."
    assert pack["bus_routes"][0]["via"] == ["Kazipara", "Agargaon"]
    assert pack["market_prices"][0]["typical_bdt"] == 450.5
    assert pack["market_prices"][0]["aliases"][2] == "চা # not a comment"
    assert pack["custom_tools"][0]["description"] == "It's a tool"
    assert pack["custom_tools"][0]["summary"] == "Line one\nLine two"
    assert pack["custom_tools"][0]["data"] == {
        "ok": True, "count": 3, "nothing": None, "nested": {"deep": [1, 2]}}


def test_yaml_subset_sequence_at_parent_indent_and_flow_map():
    pack = datapacks.parse_yaml_subset(
        "name: p\nversion: '1'\nbus_routes:\n"
        "- route: R\n  from: A\n  to: B\n  via: []\n"
        "custom_tools:\n"
        "  - name: flow_tool\n"
        "    description: d\n"
        "    summary: s\n"
        "    data: {currency: BDT, n: 2}\n"
    )
    assert datapacks.validate_pack(pack) == []
    assert pack["custom_tools"][0]["data"] == {"currency": "BDT", "n": 2}


def test_yaml_subset_rejects_unsupported_features():
    with pytest.raises(ValueError, match="anchors"):
        datapacks.parse_yaml_subset("name: &anchor pack\nversion: '1'\n")
    with pytest.raises(ValueError, match="tabs"):
        datapacks.parse_yaml_subset("name: p\n\tversion: '1'\n")
    with pytest.raises(ValueError, match="duplicate key"):
        datapacks.parse_yaml_subset("name: a\nname: b\n")


def test_load_yaml_pack_from_disk(tmp_path):
    (tmp_path / "pack.yml").write_text(
        "name: disk-yaml\nversion: '2.0'\n"
        "market_prices:\n"
        "  - item: egg\n    unit: piece\n    typical_bdt: 12\n"
        "    price_bdt_min: 10\n    price_bdt_max: 15\n"
        "    aliases: [dim]\n",
        encoding="utf-8",
    )
    result = datapacks.load_packs(tmp_path)
    assert result["errors"] == []
    assert result["packs"][0]["name"] == "disk-yaml"
    assert result["market_prices"][0]["pack"] == "disk-yaml"
