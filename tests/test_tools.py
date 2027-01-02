"""Tool handler tests. Network is always mocked - no test hits the internet."""

import pytest

from bd_civic_mcp import tools
from bd_civic_mcp.data import DHAKA_AREAS, DISTRICTS
from bd_civic_mcp.http_client import FetchError
from bd_civic_mcp.tools import TOOLS, call_tool, list_tools

EXPECTED_TOOLS = {
    "get_weather", "get_air_quality", "get_load_shedding_risk", "get_traffic",
    "plan_route_dhaka", "get_flood_risk", "get_prayer_times", "get_exam_info",
    "search_district", "get_emergency_numbers", "get_bus_routes_dhaka",
    "get_market_prices",
    "plan_my_day", "is_safe_to_travel", "farmer_advisory",
    "exam_day_assistant", "check_alerts", "subscribe_alert",
    "list_alert_subscriptions",
}


def offline(url, **kwargs):
    raise FetchError("offline in tests")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Default every test to offline; live-API tests override fetch_json."""
    monkeypatch.setattr(tools, "fetch_json", offline)


def fake_fetch(payloads):
    """Build a fetch_json stub dispatching on URL substrings."""
    def _fetch(url, **kwargs):
        for needle, payload in payloads.items():
            if needle in url:
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise FetchError(f"no stub for {url}")
    return _fetch


WEATHER_PAYLOAD = {
    "current": {
        "temperature_2m": 33.5, "apparent_temperature": 39.0,
        "relative_humidity_2m": 74, "precipitation": 0.0,
        "weather_code": 2, "wind_speed_10m": 12.0, "time": "2027-04-01T14:00",
    },
    "daily": {
        "time": ["2027-04-01", "2027-04-02", "2027-04-03"],
        "temperature_2m_max": [35, 36, 34],
        "temperature_2m_min": [26, 27, 26],
        "precipitation_probability_max": [20, 40, 60],
        "precipitation_sum": [0, 2, 8],
    },
}


def assert_envelope(result, tool):
    assert result["tool"] == tool
    for key in ("lang", "summary", "data", "source", "labels", "disclaimer",
                "provenance"):
        assert key in result
    assert isinstance(result["summary"], str) and result["summary"]


# --- registry ---------------------------------------------------------------

def test_registry_has_19_tools_with_schemas():
    assert set(TOOLS) == EXPECTED_TOOLS
    descriptors = list_tools()
    assert len(descriptors) == 19
    for descriptor in descriptors:
        assert descriptor["description"]
        schema = descriptor["inputSchema"]
        assert schema["type"] == "object"
        assert "lang" in schema["properties"]
        assert schema["properties"]["lang"]["enum"] == ["en", "bn", "banglish"]


def test_unknown_tool_and_bad_arguments():
    with pytest.raises(ValueError, match="Unknown tool"):
        call_tool("get_nonsense", {})
    with pytest.raises(ValueError, match="must be an object"):
        call_tool("get_traffic", "Farmgate")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="lang must be one of"):
        call_tool("get_traffic", {"area": "Farmgate", "lang": "fr"})


# --- weather / air / load-shedding ------------------------------------------

def test_weather_live(monkeypatch):
    monkeypatch.setattr(tools, "fetch_json",
                        fake_fetch({"api.open-meteo.com": WEATHER_PAYLOAD}))
    result = call_tool("get_weather", {"city": "Dhaka"})
    assert_envelope(result, "get_weather")
    assert result["data"]["temperature_c"] == 33.5
    assert result["data"]["condition"] == "Partly cloudy"
    assert len(result["data"]["forecast"]) == 3
    assert result["labels"] == []
    assert "Open-Meteo" in result["source"]


def test_weather_offline_fallback_is_labelled_estimate():
    result = call_tool("get_weather", {"city": "Chattogram", "lang": "banglish"})
    assert_envelope(result, "get_weather")
    assert "estimate" in result["labels"]
    assert "offline-fallback" in result["labels"]
    assert result["lang"] == "banglish"
    assert "estimate" in result["summary"]


def test_weather_unknown_city_offline_raises():
    with pytest.raises(ValueError, match="Unknown city"):
        call_tool("get_weather", {"city": "Atlantis"})


def test_weather_geocoding_fallback(monkeypatch):
    geocode = {"results": [{"name": "Savar", "latitude": 23.86,
                             "longitude": 90.27, "country_code": "BD"}]}
    monkeypatch.setattr(tools, "fetch_json", fake_fetch({
        "geocoding-api": geocode, "api.open-meteo.com": WEATHER_PAYLOAD}))
    result = call_tool("get_weather", {"city": "Savar"})
    assert result["data"]["city"] == "Savar"


def test_air_quality_live(monkeypatch):
    payload = {"current": {"pm2_5": 88.0, "pm10": 140.0, "us_aqi": 168,
                           "european_aqi": 90, "carbon_monoxide": 900,
                           "nitrogen_dioxide": 40, "ozone": 30,
                           "time": "2027-01-01T10:00"}}
    monkeypatch.setattr(tools, "fetch_json",
                        fake_fetch({"air-quality-api": payload}))
    result = call_tool("get_air_quality", {"city": "Dhaka"})
    assert_envelope(result, "get_air_quality")
    assert result["data"]["us_aqi"] == 168
    assert result["data"]["category"] == "unhealthy"
    assert result["data"]["health_advice"]


def test_air_quality_offline_fallback_and_aqi_math():
    result = call_tool("get_air_quality", {"city": "Dhaka", "lang": "bn"})
    assert "estimate" in result["labels"]
    assert result["data"]["us_aqi"] is not None
    assert tools._aqi_from_pm25(10) <= 50
    assert 150 < tools._aqi_from_pm25(100) <= 200


def test_load_shedding_hot_day_high_risk(monkeypatch):
    hot = {"current": {**WEATHER_PAYLOAD["current"], "temperature_2m": 38.0,
                       "relative_humidity_2m": 80},
           "daily": WEATHER_PAYLOAD["daily"]}
    monkeypatch.setattr(tools, "fetch_json",
                        fake_fetch({"api.open-meteo.com": hot}))
    result = call_tool("get_load_shedding_risk", {"city": "Dhaka"})
    assert_envelope(result, "get_load_shedding_risk")
    assert result["data"]["risk_level"] in ("high", "very high")
    assert result["data"]["likely_windows"]
    assert "estimate" in result["labels"]
    assert "synthetic supply" in result["disclaimer"]


def test_load_shedding_offline_still_works():
    result = call_tool("get_load_shedding_risk", {"city": "Khulna"})
    assert 0 <= result["data"]["risk_score_0_100"] <= 100


# --- traffic / route ----------------------------------------------------------

def test_traffic_known_and_unknown_area():
    result = call_tool("get_traffic", {"area": "farmgate"})
    assert_envelope(result, "get_traffic")
    assert result["data"]["area"] == "Farmgate"
    assert 0 <= result["data"]["congestion_index_0_1"] <= 1
    assert "simulated" in result["labels"]
    with pytest.raises(ValueError, match="Unknown Dhaka area"):
        call_tool("get_traffic", {"area": "Paris"})


def test_dhaka_has_32_areas():
    assert len(DHAKA_AREAS) == 32


def test_route_uttara_to_motijheel():
    result = call_tool("plan_route_dhaka",
                       {"from_area": "Uttara", "to_area": "Motijheel"})
    assert_envelope(result, "plan_route_dhaka")
    data = result["data"]
    assert data["route"][0] == "Uttara"
    assert data["route"][-1] == "Motijheel"
    assert data["distance_km"] > 5
    assert data["eta_minutes"] > 10
    assert data["alternative"] is None or data["alternative"]["route"] != data["route"]


def test_route_same_area_and_invalid():
    result = call_tool("plan_route_dhaka",
                       {"from_area": "Gulshan", "to_area": "Gulshan"})
    assert result["data"]["eta_minutes"] == 0
    with pytest.raises(ValueError):
        call_tool("plan_route_dhaka", {"from_area": "Gulshan", "to_area": "Nope"})


# --- flood / prayer -----------------------------------------------------------

def test_flood_risk_with_heavy_rain(monkeypatch):
    payload = {"daily": {"time": ["2027-07-01", "2027-07-02", "2027-07-03"],
                         "precipitation_sum": [60, 55, 40]}}
    monkeypatch.setattr(tools, "fetch_json",
                        fake_fetch({"api.open-meteo.com": payload}))
    result = call_tool("get_flood_risk", {"district": "Sunamganj"})
    assert_envelope(result, "get_flood_risk")
    assert result["data"]["forecast_rain_next_3_days_mm"] == 155
    assert result["data"]["historical_proneness"] == "high"
    assert result["data"]["risk_score_0_100"] >= 55
    assert "estimate" in result["labels"]


def test_flood_risk_offline_and_unknown_district():
    result = call_tool("get_flood_risk", {"district": "Kurigram"})
    assert "offline-fallback" in result["labels"]
    with pytest.raises(ValueError, match="Unknown district"):
        call_tool("get_flood_risk", {"district": "Atlantis"})


def test_prayer_times_api(monkeypatch):
    payload = {"data": {"timings": {
        "Fajr": "05:21 (+06)", "Sunrise": "06:41 (+06)", "Dhuhr": "12:05 (+06)",
        "Asr": "15:47 (+06)", "Maghrib": "17:24 (+06)", "Isha": "18:43 (+06)"}}}
    monkeypatch.setattr(tools, "fetch_json", fake_fetch({"aladhan": payload}))
    result = call_tool("get_prayer_times",
                       {"city": "Dhaka", "date": "2027-01-01"})
    assert_envelope(result, "get_prayer_times")
    assert result["data"]["times"]["Fajr"] == "05:21"
    assert result["labels"] == []


def test_prayer_times_offline_astronomical_fallback():
    result = call_tool("get_prayer_times",
                       {"city": "Dhaka", "date": "2027-01-01", "lang": "banglish"})
    assert "offline-fallback" in result["labels"]
    times = result["data"]["times"]
    ordered = [times[k] for k in
               ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")]
    assert ordered == sorted(ordered)
    # Dhaka in early January: Fajr ~05:20, Maghrib ~17:25 (few-min tolerance).
    assert "05:" <= times["Fajr"] <= "05:40"
    assert "17:10" <= times["Maghrib"] <= "17:40"


def test_prayer_times_invalid_date():
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        call_tool("get_prayer_times", {"city": "Dhaka", "date": "01/01/2027"})


# --- curated datasets ---------------------------------------------------------

def test_exam_info():
    result = call_tool("get_exam_info", {"exam": "ssc"})
    assert_envelope(result, "get_exam_info")
    assert result["data"]["exam"] == "SSC"
    assert any("educationboard" in url
               for url in result["data"]["official_sources"])
    with pytest.raises(ValueError, match="exam must be one of"):
        call_tool("get_exam_info", {"exam": "BCS"})


def test_districts_dataset_is_all_64():
    assert len(DISTRICTS) == 64
    assert len({d["name"] for d in DISTRICTS}) == 64
    assert len({d["division"] for d in DISTRICTS}) == 8
    for district in DISTRICTS:
        assert district["population_approx"] > 0
        assert district["area_km2_approx"] > 0
        assert district["known_for"]


def test_search_district_exact_match_first():
    result = call_tool("search_district", {"query": "Sylhet"})
    assert_envelope(result, "search_district")
    assert result["data"]["matches"][0]["name"] == "Sylhet"
    empty = call_tool("search_district", {"query": "zzzz"})
    assert empty["data"]["matches"] == []


def test_emergency_numbers():
    result = call_tool("get_emergency_numbers", {})
    numbers = {e["number"] for e in result["data"]["numbers"]}
    assert {"999", "333", "109", "1098"} <= numbers
    fire = call_tool("get_emergency_numbers", {"category": "fire"})
    assert all("fire" in e["categories"] for e in fire["data"]["numbers"])
    utility = call_tool("get_emergency_numbers", {"category": "utility"})
    assert utility["data"]["note"]
    with pytest.raises(ValueError, match="category must be one of"):
        call_tool("get_emergency_numbers", {"category": "pizza"})


def test_bus_routes_search():
    result = call_tool("get_bus_routes_dhaka",
                       {"from": "Uttara", "to": "Motijheel"})
    assert_envelope(result, "get_bus_routes_dhaka")
    assert result["data"]["route_count"] >= 1
    assert "sample" in result["labels"]
    all_routes = call_tool("get_bus_routes_dhaka", {})
    assert all_routes["data"]["route_count"] >= 15


def test_market_prices():
    result = call_tool("get_market_prices", {"item": "rice"})
    assert_envelope(result, "get_market_prices")
    assert result["data"]["items"]
    assert "sample" in result["labels"]
    assert "not live" in result["disclaimer"]
    everything = call_tool("get_market_prices", {})
    assert len(everything["data"]["items"]) >= 13
    with pytest.raises(ValueError, match="No sample price"):
        call_tool("get_market_prices", {"item": "gold"})
