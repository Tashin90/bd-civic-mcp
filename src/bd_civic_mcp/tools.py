"""Tool registry and handlers for BD Civic MCP.

Public interface for sibling modules (API/dashboard) and the MCP server:

* ``TOOLS``: dict mapping tool name -> {"description", "inputSchema", "handler"}
* ``list_tools()``: MCP tool descriptors (name/description/inputSchema)
* ``call_tool(name, arguments)``: run a tool, return a JSON-serializable dict.
  Raises ``ValueError`` for unknown tools or invalid input.

Every result envelope contains: ``tool``, ``lang``, ``summary`` (human,
localized), ``data``, ``source``, ``labels`` (e.g. "estimate", "simulated",
"sample"), ``disclaimer`` and ``provenance`` (``source``, ``fetched_at``,
``confidence`` 0-1, ``is_live``, ``is_estimate``) so AI clients can judge
how much to trust each answer.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import urllib.parse
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .data import (
    BUS_ROUTES,
    CITY_ALIASES,
    CITY_COORDS,
    DHAKA_AREAS,
    DHAKA_EDGES,
    DISTRICTS,
    DIVISION_COORDS,
    EMERGENCY_NUMBERS,
    EXAM_INFO,
    FLOOD_PRONENESS,
    MARKET_PRICES,
)
from .http_client import FetchError, fetch_json
from .i18n import LANGS, normalize_lang, pick

Handler = Callable[[dict], dict]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def now_dhaka() -> datetime:
    """Current time in Asia/Dhaka (UTC+6, no DST)."""
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("Asia/Dhaka"))
    except Exception:  # pragma: no cover - tzdata missing fallback
        return datetime.now(timezone(timedelta(hours=6)))


_ESTIMATE_LABELS = {
    "estimate", "simulated", "sample", "guidance", "offline-fallback",
    "curated", "community-data-pack",
}


def _provenance(
    source: str,
    labels: list[str],
    confidence: float | None = None,
    is_live: bool | None = None,
) -> dict:
    """Data provenance/confidence block attached to every result."""
    estimate = bool(_ESTIMATE_LABELS & set(labels))
    if is_live is None:
        is_live = not estimate
    if confidence is None:
        if "offline-fallback" in labels:
            confidence = 0.35
        elif "simulated" in labels:
            confidence = 0.5
        elif "sample" in labels or "guidance" in labels:
            confidence = 0.55
        elif "curated" in labels:
            confidence = 0.8
        elif estimate:
            confidence = 0.65
        else:
            confidence = 0.9
    return {
        "source": source,
        "fetched_at": now_dhaka().isoformat(timespec="seconds"),
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "is_live": bool(is_live),
        "is_estimate": bool(estimate or not is_live),
    }


def _envelope(
    tool: str,
    lang: str,
    summary: str,
    data: dict,
    source: str,
    labels: list[str] | None = None,
    disclaimer: str = "",
    confidence: float | None = None,
    is_live: bool | None = None,
) -> dict:
    labels = labels or []
    return {
        "tool": tool,
        "lang": lang,
        "summary": summary,
        "data": data,
        "source": source,
        "labels": labels,
        "disclaimer": disclaimer,
        "provenance": _provenance(source, labels, confidence, is_live),
    }


def _require_str(args: dict, field: str) -> str:
    value = args.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' is required and must be a non-empty string")
    return value.strip()


def _optional_str(args: dict, field: str) -> str | None:
    value = args.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"'{field}' must be a string")
    return value.strip() or None


def _normalize_place(name: str) -> str:
    return " ".join(name.strip().lower().replace("-", " ").split())


def resolve_city(city: str) -> tuple[str, float, float]:
    """Resolve a Bangladesh city/district name to (display_name, lat, lng).

    Uses built-in coordinates first, then the Open-Meteo geocoding API.
    Raises ValueError if the place cannot be resolved.
    """
    key = _normalize_place(city)
    key = CITY_ALIASES.get(key, key)
    if key in CITY_COORDS:
        lat, lng = CITY_COORDS[key]
        return key.title() if key != "cox's bazar" else "Cox's Bazar", lat, lng
    # District names without a dedicated coordinate entry.
    for district in DISTRICTS:
        if _normalize_place(district["name"]) == key:
            lat, lng = DIVISION_COORDS[district["division"]]
            return district["name"], lat, lng
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode(
            {"name": city, "count": 5, "language": "en", "format": "json"}
        )
    )
    try:
        payload = fetch_json(url)
    except FetchError as exc:
        raise ValueError(
            f"Unknown city {city!r} and geocoding is unavailable offline. "
            f"Try a major city such as Dhaka, Chattogram, Khulna, Rajshahi or Sylhet."
        ) from exc
    results = payload.get("results") or []
    for result in results:
        if result.get("country_code") == "BD":
            return (
                result.get("name", city),
                float(result["latitude"]),
                float(result["longitude"]),
            )
    raise ValueError(f"Could not find a Bangladesh city/district named {city!r}")


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# 1. Weather (Open-Meteo, offline seasonal fallback)
# ---------------------------------------------------------------------------

_WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Fog", 51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 80: "Light rain showers",
    81: "Rain showers", 82: "Violent rain showers", 95: "Thunderstorm",
    96: "Thunderstorm with hail", 99: "Thunderstorm with hail",
}

# month -> (typical temp C, humidity %, rain probability %): Dhaka-ish seasonal norms
_SEASONAL_WEATHER = {
    1: (20, 70, 5), 2: (23, 65, 10), 3: (28, 60, 15), 4: (31, 70, 30),
    5: (31, 78, 55), 6: (30, 85, 75), 7: (29, 87, 85), 8: (29, 86, 80),
    9: (29, 83, 65), 10: (28, 78, 35), 11: (25, 72, 10), 12: (21, 72, 5),
}


def _fetch_weather(display: str, lat: float, lng: float) -> dict:
    """Return raw weather data dict; raise FetchError if the API is unreachable."""
    params = {
        "latitude": lat,
        "longitude": lng,
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m"
        ),
        "daily": (
            "temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max,precipitation_sum,sunrise,sunset"
        ),
        "timezone": "Asia/Dhaka",
        "forecast_days": 3,
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    payload = fetch_json(url)
    current = payload.get("current") or {}
    if "temperature_2m" not in current:
        raise FetchError("unexpected weather API response")
    daily = payload.get("daily") or {}
    forecast = []
    for i, day in enumerate(daily.get("time") or []):
        forecast.append(
            {
                "date": day,
                "temp_max_c": _at(daily.get("temperature_2m_max"), i),
                "temp_min_c": _at(daily.get("temperature_2m_min"), i),
                "rain_probability_percent": _at(
                    daily.get("precipitation_probability_max"), i
                ),
                "rain_mm": _at(daily.get("precipitation_sum"), i),
                "sunrise": _at(daily.get("sunrise"), i),
                "sunset": _at(daily.get("sunset"), i),
            }
        )
    code = current.get("weather_code")
    return {
        "city": display,
        "latitude": lat,
        "longitude": lng,
        "temperature_c": current.get("temperature_2m"),
        "feels_like_c": current.get("apparent_temperature"),
        "humidity_percent": current.get("relative_humidity_2m"),
        "precipitation_mm": current.get("precipitation"),
        "wind_kmh": current.get("wind_speed_10m"),
        "condition": _WEATHER_CODES.get(code, "Unknown"),
        "observed_at": current.get("time"),
        "forecast": forecast,
    }


def _at(values: Any, index: int) -> Any:
    if isinstance(values, list) and index < len(values):
        return values[index]
    return None


def _seasonal_weather(display: str, lat: float, lng: float) -> dict:
    now = now_dhaka()
    temp, humidity, rain_prob = _SEASONAL_WEATHER[now.month]
    # Simple diurnal shaping: cooler at night, hottest mid-afternoon.
    hour_offset = -3 if now.hour < 6 else (2 if 12 <= now.hour <= 16 else 0)
    temp_now = temp + hour_offset
    return {
        "city": display,
        "latitude": lat,
        "longitude": lng,
        "temperature_c": temp_now,
        "feels_like_c": temp_now + (3 if humidity > 75 else 1),
        "humidity_percent": humidity,
        "precipitation_mm": None,
        "wind_kmh": 10,
        "condition": "Seasonal estimate (live data unavailable)",
        "observed_at": now.isoformat(timespec="minutes"),
        "forecast": [
            {
                "date": (now.date() + timedelta(days=i)).isoformat(),
                "temp_max_c": temp + 3,
                "temp_min_c": temp - 4,
                "rain_probability_percent": rain_prob,
                "rain_mm": None,
                "sunrise": None,
                "sunset": None,
            }
            for i in range(3)
        ],
    }


def get_weather(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    city = _require_str(args, "city")
    display, lat, lng = resolve_city(city)
    labels: list[str] = []
    try:
        data = _fetch_weather(display, lat, lng)
        source = "Open-Meteo forecast API (open-meteo.com)"
        disclaimer = "Forecast data from Open-Meteo; conditions can change quickly."
    except FetchError:
        data = _seasonal_weather(display, lat, lng)
        labels = ["estimate", "offline-fallback"]
        source = "Seasonal climate norms for Bangladesh (live API unreachable)"
        disclaimer = (
            "ESTIMATE ONLY: live weather could not be fetched, so seasonal "
            "typical values are shown. Do not use for safety decisions."
        )
    temp = data["temperature_c"]
    summary = pick(
        lang,
        f"{display}: {temp}°C, {data['condition'].lower()}, "
        f"humidity {data['humidity_percent']}%.",
        f"{display}: {temp}°C, আর্দ্রতা {data['humidity_percent']}%।",
        f"{display} te ekhon {temp}°C, humidity {data['humidity_percent']}%.",
    )
    if labels:
        summary += pick(
            lang,
            " (seasonal estimate, live data unavailable)",
            " (ঋতুভিত্তিক অনুমান, লাইভ তথ্য পাওয়া যায়নি)",
            " (seasonal estimate, live data paoa jay nai)",
        )
    return _envelope("get_weather", lang, summary, data, source, labels, disclaimer)


# ---------------------------------------------------------------------------
# 2. Air quality (Open-Meteo air-quality API, offline fallback)
# ---------------------------------------------------------------------------

_SEASONAL_PM25 = {1: 150, 2: 130, 3: 100, 4: 80, 5: 60, 6: 40,
                  7: 35, 8: 35, 9: 45, 10: 70, 11: 110, 12: 150}


def _aqi_from_pm25(pm25: float) -> int:
    """US EPA AQI from PM2.5 (ug/m3), piecewise linear approximation."""
    breakpoints = [
        (0.0, 12.0, 0, 50), (12.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200), (150.5, 250.4, 201, 300),
        (250.5, 350.4, 301, 400), (350.5, 500.4, 401, 500),
    ]
    for c_lo, c_hi, a_lo, a_hi in breakpoints:
        if c_lo <= pm25 <= c_hi:
            return round((a_hi - a_lo) / (c_hi - c_lo) * (pm25 - c_lo) + a_lo)
    return 500


def _aqi_advice(aqi: float | None) -> tuple[str, str]:
    if aqi is None:
        return "unknown", "Air quality data unavailable; check local monitoring."
    if aqi <= 50:
        return "good", "Air is clean; outdoor activity is fine for everyone."
    if aqi <= 100:
        return "moderate", "Acceptable; unusually sensitive people should take care."
    if aqi <= 150:
        return ("unhealthy for sensitive groups",
                "Children, elderly and asthma patients should limit long outdoor exertion.")
    if aqi <= 200:
        return ("unhealthy",
                "Everyone may feel effects; wear a mask outdoors, limit exertion.")
    if aqi <= 300:
        return ("very unhealthy",
                "Avoid outdoor exertion; keep windows closed, use a purifier if available.")
    return ("hazardous",
            "Health emergency conditions; stay indoors as much as possible.")


def get_air_quality(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    city = _require_str(args, "city")
    display, lat, lng = resolve_city(city)
    labels: list[str] = []
    params = {
        "latitude": lat, "longitude": lng,
        "current": "pm2_5,pm10,us_aqi,european_aqi,carbon_monoxide,nitrogen_dioxide,ozone",
        "timezone": "Asia/Dhaka",
    }
    url = "https://air-quality-api.open-meteo.com/v1/air-quality?" + urllib.parse.urlencode(params)
    try:
        payload = fetch_json(url)
        current = payload.get("current") or {}
        if current.get("pm2_5") is None and current.get("us_aqi") is None:
            raise FetchError("unexpected air-quality API response")
        pm25 = current.get("pm2_5")
        aqi = current.get("us_aqi")
        if aqi is None and pm25 is not None:
            aqi = _aqi_from_pm25(float(pm25))
        data = {
            "city": display, "latitude": lat, "longitude": lng,
            "pm2_5_ug_m3": pm25, "pm10_ug_m3": current.get("pm10"),
            "us_aqi": aqi, "european_aqi": current.get("european_aqi"),
            "carbon_monoxide_ug_m3": current.get("carbon_monoxide"),
            "nitrogen_dioxide_ug_m3": current.get("nitrogen_dioxide"),
            "ozone_ug_m3": current.get("ozone"),
            "observed_at": current.get("time"),
        }
        source = "Open-Meteo air-quality API (CAMS model data)"
        disclaimer = "Modelled air-quality data, not a ground station reading."
    except FetchError:
        pm25 = _SEASONAL_PM25[now_dhaka().month]
        # Dhaka is typically worse than the national seasonal norm.
        if display.lower() == "dhaka":
            pm25 = round(pm25 * 1.3)
        aqi = _aqi_from_pm25(pm25)
        data = {
            "city": display, "latitude": lat, "longitude": lng,
            "pm2_5_ug_m3": pm25, "pm10_ug_m3": round(pm25 * 1.6),
            "us_aqi": aqi, "european_aqi": None,
            "carbon_monoxide_ug_m3": None, "nitrogen_dioxide_ug_m3": None,
            "ozone_ug_m3": None,
            "observed_at": now_dhaka().isoformat(timespec="minutes"),
        }
        labels = ["estimate", "offline-fallback"]
        source = "Seasonal estimate for Bangladesh (live API unreachable)"
        disclaimer = (
            "ESTIMATE ONLY: live air-quality data could not be fetched; "
            "seasonal typical values are shown."
        )
    category, advice = _aqi_advice(data["us_aqi"])
    data["category"] = category
    data["health_advice"] = advice
    summary = pick(
        lang,
        f"{display} air quality: US AQI {data['us_aqi']} ({category}), "
        f"PM2.5 {data['pm2_5_ug_m3']} µg/m³. {advice}",
        f"{display} এর বায়ুর মান: AQI {data['us_aqi']} ({category}), "
        f"PM2.5 {data['pm2_5_ug_m3']} µg/m³।",
        f"{display} er batash: AQI {data['us_aqi']} ({category}), "
        f"PM2.5 {data['pm2_5_ug_m3']} µg/m³. {advice}",
    )
    return _envelope("get_air_quality", lang, summary, data, source, labels, disclaimer)


# ---------------------------------------------------------------------------
# 3. Load-shedding risk (weather-driven estimate model)
# ---------------------------------------------------------------------------


def get_load_shedding_risk(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    city = _require_str(args, "city")
    weather = get_weather({"city": city, "lang": "en"})
    wdata = weather["data"]
    temp = float(wdata.get("temperature_c") or 30)
    humidity = float(wdata.get("humidity_percent") or 70)
    now = now_dhaka()

    # Demand index: AC/fan load rises steeply above ~28C; humidity adds load.
    demand_index = 45 + max(0.0, temp - 26) * 6 + max(0.0, humidity - 65) * 0.35
    if 18 <= now.hour <= 23:  # evening peak
        demand_index += 12
    elif 11 <= now.hour <= 16:  # midday peak
        demand_index += 8
    # Synthetic supply assumption (stated openly): effective available supply
    # is modelled as a fixed capacity index; the gap drives the risk score.
    assumed_supply_index = 78
    gap = demand_index - assumed_supply_index
    risk_score = max(2, min(97, round(38 + gap * 1.6)))
    if risk_score < 30:
        level, windows = "low", []
    elif risk_score < 55:
        level, windows = "moderate", ["19:00-22:00 (evening peak)"]
    elif risk_score < 75:
        level, windows = "high", ["12:00-15:00", "19:00-23:00 (evening peak)"]
    else:
        level, windows = "very high", ["11:00-16:00", "18:00-24:00 (evening peak)"]

    data = {
        "city": wdata["city"],
        "risk_level": level,
        "risk_score_0_100": risk_score,
        "temperature_c": temp,
        "humidity_percent": humidity,
        "demand_index": round(demand_index, 1),
        "assumed_supply_index": assumed_supply_index,
        "likely_windows": windows,
        "tips": [
            "Charge phones/power banks before the evening peak",
            "Keep IPS/generator fuel ready if outages affect you",
            "Check your distribution company (DPDC/DESCO/NESCO/WZPDCL/PBS) notices",
        ],
        "weather_source_labels": weather["labels"],
    }
    summary = pick(
        lang,
        f"Load-shedding risk in {wdata['city']} today: {level} "
        f"({risk_score}/100) at {temp}°C. This is a weather-driven estimate, "
        "not an official schedule.",
        f"{wdata['city']}তে আজ লোডশেডিংয়ের ঝুঁকি: {level} ({risk_score}/100)। "
        "এটি আবহাওয়া-ভিত্তিক অনুমান, সরকারি সময়সূচি নয়।",
        f"{wdata['city']} te aj load-shedding risk: {level} ({risk_score}/100), "
        f"temp {temp}°C. Eta weather-based estimate, official schedule na.",
    )
    return _envelope(
        "get_load_shedding_risk", lang, summary, data,
        source="BD Civic weather-driven model on Open-Meteo/seasonal weather",
        labels=["estimate", "simulated"],
        disclaimer=(
            "ESTIMATE ONLY: synthetic supply assumption (fixed capacity index) "
            "vs weather-driven demand. Not official PDB/NLDC data and not a "
            "load-shedding schedule; actual outages depend on generation, fuel "
            "and local feeder faults."
        ),
    )


# ---------------------------------------------------------------------------
# 4 & 5. Dhaka traffic simulation + routing
# ---------------------------------------------------------------------------


def _resolve_area(name: str) -> str:
    key = _normalize_place(name).replace(" ", "-")
    aliases = {"mirpur": "Mirpur-10", "bashundhara-r/a": "Bashundhara", "old-dhaka": "Lalbagh"}
    if key in aliases:
        return aliases[key]
    for area in DHAKA_AREAS:
        if _normalize_place(area).replace(" ", "-") == key:
            return area
    # Loose contains match, e.g. "mirpur" -> ambiguous, so only unique hits.
    matches = [a for a in DHAKA_AREAS if key in _normalize_place(a).replace(" ", "-")]
    if len(matches) == 1:
        return matches[0]
    raise ValueError(
        f"Unknown Dhaka area {name!r}. Known areas: {', '.join(sorted(DHAKA_AREAS))}"
    )


def _congestion(area: str, when: datetime) -> float:
    """Simulated congestion 0..1 with rush-hour shaping (Asia/Dhaka)."""
    _, _, base = DHAKA_AREAS[area]
    hour = when.hour + when.minute / 60
    weekend = when.weekday() in (4, 5)  # Friday-Saturday weekend in Bangladesh
    peak = 0.0
    if not weekend:
        peak += 0.34 * math.exp(-((hour - 9) ** 2) / 3.5)   # morning rush
        peak += 0.38 * math.exp(-((hour - 18.5) ** 2) / 4.5)  # evening rush
        peak += 0.12 * math.exp(-((hour - 13.5) ** 2) / 6)  # midday bump
    else:
        peak += 0.10 * math.exp(-((hour - 12) ** 2) / 8)
        peak += 0.16 * math.exp(-((hour - 19) ** 2) / 6)
    seed = f"{area}|{when.date()}|{when.hour}"
    jitter = int(hashlib.md5(seed.encode()).hexdigest()[:6], 16) / 0xFFFFFF * 0.14 - 0.04
    return max(0.05, min(0.97, base * 0.55 + peak + jitter))


def _traffic_level(congestion: float) -> str:
    if congestion < 0.35:
        return "light"
    if congestion < 0.55:
        return "moderate"
    if congestion < 0.75:
        return "heavy"
    return "severe"


def _avg_speed_kmh(congestion: float) -> float:
    return round(max(4.0, 34 * (1 - congestion) + 3), 1)


def get_traffic(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    area = _resolve_area(_require_str(args, "area"))
    now = now_dhaka()
    congestion = _congestion(area, now)
    level = _traffic_level(congestion)
    lat, lng, _ = DHAKA_AREAS[area]
    data = {
        "area": area, "latitude": lat, "longitude": lng,
        "congestion_index_0_1": round(congestion, 2),
        "level": level,
        "average_speed_kmh": _avg_speed_kmh(congestion),
        "delay_factor_vs_free_flow": round(1 + congestion * 2.2, 2),
        "local_time": now.isoformat(timespec="minutes"),
        "advice": (
            "Avoid if possible; consider metro rail or alternate roads."
            if level in ("heavy", "severe")
            else "Traffic is moving; normal travel time expected."
        ),
    }
    summary = pick(
        lang,
        f"{area} traffic now: {level} (congestion {round(congestion, 2)}), "
        f"average speed ~{data['average_speed_kmh']} km/h. Simulated estimate.",
        f"{area}তে এখন যানজট: {level}, গড় গতি ~{data['average_speed_kmh']} km/h। "
        "এটি সিমুলেটেড অনুমান।",
        f"{area} te ekhon traffic {level}, average speed "
        f"~{data['average_speed_kmh']} km/h. Eta simulated estimate.",
    )
    return _envelope(
        "get_traffic", lang, summary, data,
        source="BD Civic Dhaka congestion simulation (rush-hour model, Asia/Dhaka)",
        labels=["simulated", "estimate"],
        disclaimer=(
            "SIMULATED: modelled from typical rush-hour patterns, not live "
            "traffic sensors. Accidents, rain and VIP movement can change "
            "conditions suddenly."
        ),
    )


def _route_graph(when: datetime) -> dict[str, list[tuple[str, float, float]]]:
    graph: dict[str, list[tuple[str, float, float]]] = {a: [] for a in DHAKA_AREAS}
    for a, b in DHAKA_EDGES:
        lat1, lng1, _ = DHAKA_AREAS[a]
        lat2, lng2, _ = DHAKA_AREAS[b]
        distance = _haversine_km(lat1, lng1, lat2, lng2) * 1.25  # road factor
        congestion = (_congestion(a, when) + _congestion(b, when)) / 2
        minutes = distance / _avg_speed_kmh(congestion) * 60
        graph[a].append((b, distance, minutes))
        graph[b].append((a, distance, minutes))
    return graph


def _dijkstra(
    graph: dict[str, list[tuple[str, float, float]]],
    start: str,
    goal: str,
    penalized: set[str] | None = None,
) -> tuple[list[str], float, float] | None:
    penalized = penalized or set()
    dist: dict[str, float] = {start: 0.0}
    prev: dict[str, tuple[str, float, float]] = {}
    queue: list[tuple[float, str]] = [(0.0, start)]
    visited: set[str] = set()
    while queue:
        cost, node = heapq.heappop(queue)
        if node in visited:
            continue
        visited.add(node)
        if node == goal:
            break
        for neighbour, km, minutes in graph[node]:
            weight = minutes * (2.5 if neighbour in penalized else 1.0)
            new_cost = cost + weight
            if neighbour not in dist or new_cost < dist[neighbour]:
                dist[neighbour] = new_cost
                prev[neighbour] = (node, km, minutes)
                heapq.heappush(queue, (new_cost, neighbour))
    if goal not in dist:
        return None
    path, total_km, total_min = [goal], 0.0, 0.0
    node = goal
    while node != start:
        parent, km, minutes = prev[node]
        total_km += km
        total_min += minutes
        node = parent
        path.append(node)
    return list(reversed(path)), total_km, total_min


def plan_route_dhaka(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    start = _resolve_area(_require_str(args, "from_area"))
    goal = _resolve_area(_require_str(args, "to_area"))
    now = now_dhaka()
    if start == goal:
        data = {"from_area": start, "to_area": goal, "route": [start], "via": [],
                "distance_km": 0, "eta_minutes": 0, "alternative": None}
        summary = pick(lang, f"You are already in {start}.",
                       f"আপনি ইতিমধ্যে {start}তেই আছেন।",
                       f"Apni already {start} tei achen.")
        return _envelope("plan_route_dhaka", lang, summary, data,
                         "BD Civic Dhaka route graph", ["simulated", "estimate"],
                         "SIMULATED estimate based on typical congestion.")
    graph = _route_graph(now)
    best = _dijkstra(graph, start, goal)
    if best is None:  # pragma: no cover - graph is connected by construction
        raise ValueError(f"No route found between {start} and {goal}")
    path, km, minutes = best
    alternative = None
    intermediates = set(path[1:-1])
    if intermediates:
        alt = _dijkstra(graph, start, goal, penalized=intermediates)
        if alt and alt[0] != path:
            alternative = {
                "route": alt[0], "via": alt[0][1:-1],
                "distance_km": round(alt[1], 1),
                "eta_minutes": round(alt[2]),
            }
    data = {
        "from_area": start, "to_area": goal,
        "route": path, "via": path[1:-1],
        "distance_km": round(km, 1), "eta_minutes": round(minutes),
        "alternative": alternative,
        "local_time": now.isoformat(timespec="minutes"),
    }
    via_text = " → ".join(path)
    summary = pick(
        lang,
        f"{start} to {goal}: ~{round(km, 1)} km, ~{round(minutes)} min via {via_text}. "
        "Simulated estimate.",
        f"{start} থেকে {goal}: ~{round(km, 1)} km, ~{round(minutes)} মিনিট, "
        f"পথ: {via_text}। সিমুলেটেড অনুমান।",
        f"{start} theke {goal}: ~{round(km, 1)} km, ~{round(minutes)} min, "
        f"via {via_text}. Simulated estimate.",
    )
    return _envelope(
        "plan_route_dhaka", lang, summary, data,
        source="BD Civic Dhaka area graph + congestion simulation (Dijkstra)",
        labels=["simulated", "estimate"],
        disclaimer=(
            "SIMULATED: ETA uses modelled congestion and approximate road "
            "distances, not live traffic. Allow extra time for important trips."
        ),
    )


# ---------------------------------------------------------------------------
# 6. Flood risk (rainfall forecast + season + proneness)
# ---------------------------------------------------------------------------


def get_flood_risk(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    district_name = _require_str(args, "district")
    key = CITY_ALIASES.get(_normalize_place(district_name), _normalize_place(district_name))
    district = next(
        (d for d in DISTRICTS if _normalize_place(d["name"]) == key), None
    )
    if district is None:
        raise ValueError(
            f"Unknown district {district_name!r}. Use search_district to find valid names."
        )
    display, lat, lng = resolve_city(district["name"])
    now = now_dhaka()
    labels = ["estimate"]
    rain_3d: float | None = None
    try:
        params = {
            "latitude": lat, "longitude": lng,
            "daily": "precipitation_sum", "timezone": "Asia/Dhaka",
            "forecast_days": 3,
        }
        url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
        payload = fetch_json(url)
        sums = (payload.get("daily") or {}).get("precipitation_sum") or []
        rain_3d = round(sum(v for v in sums if isinstance(v, (int, float))), 1)
        source = "Open-Meteo rainfall forecast + BD Civic proneness dataset"
    except FetchError:
        # Seasonal assumption: heavy in monsoon, near-zero in dry winter.
        rain_3d = {6: 90, 7: 120, 8: 110, 9: 80, 5: 50, 10: 30}.get(now.month, 5)
        labels.append("offline-fallback")
        source = "Seasonal rainfall assumption + BD Civic proneness dataset"

    # Real river-discharge signal from the Open-Meteo Flood API (GloFAS,
    # free, no key). Optional: failure just drops the signal, labelled.
    river_discharge = None
    try:
        flood_params = {
            "latitude": lat, "longitude": lng,
            "daily": "river_discharge", "forecast_days": 7,
        }
        flood_url = (
            "https://flood-api.open-meteo.com/v1/flood?"
            + urllib.parse.urlencode(flood_params)
        )
        flood_payload = fetch_json(flood_url)
        discharges = [
            v for v in ((flood_payload.get("daily") or {}).get("river_discharge") or [])
            if isinstance(v, (int, float))
        ]
        if discharges:
            river_discharge = {
                "today_m3_s": round(discharges[0], 1),
                "max_next_7_days_m3_s": round(max(discharges), 1),
                "trend": (
                    "rising" if discharges[-1] > discharges[0] * 1.1
                    else "falling" if discharges[-1] < discharges[0] * 0.9
                    else "steady"
                ),
                "source": "Open-Meteo Flood API (GloFAS river discharge)",
            }
            source += " + Open-Meteo Flood API river discharge"
    except FetchError:
        river_discharge = None

    proneness = FLOOD_PRONENESS.get(key, "low")
    score = {"high": 35, "medium": 20, "low": 8}[proneness]
    score += min(40, rain_3d * 0.35)
    monsoon = now.month in (6, 7, 8, 9)
    if monsoon:
        score += 15
    elif now.month in (5, 10):
        score += 7
    score = max(2, min(97, round(score)))
    level = ("low" if score < 30 else "moderate" if score < 55
             else "high" if score < 75 else "very high")
    data = {
        "district": district["name"], "division": district["division"],
        "risk_level": level, "risk_score_0_100": score,
        "historical_proneness": proneness,
        "forecast_rain_next_3_days_mm": rain_3d,
        "river_discharge": river_discharge,
        "monsoon_season": monsoon,
        "advice": (
            "Follow FFWC/BMD bulletins, keep documents and dry food ready, "
            "avoid flooded roads." if level in ("high", "very high")
            else "No major flood signal; still follow official weather bulletins in monsoon."
        ),
        "official_sources": ["https://www.ffwc.gov.bd (Flood Forecasting & Warning Centre)",
                             "https://www.bmd.gov.bd (Bangladesh Meteorological Department)"],
    }
    summary = pick(
        lang,
        f"Flood risk in {district['name']}: {level} ({score}/100); "
        f"~{rain_3d} mm rain forecast over 3 days, proneness {proneness}. Estimate only.",
        f"{district['name']} জেলায় বন্যার ঝুঁকি: {level} ({score}/100); "
        f"৩ দিনে ~{rain_3d} mm বৃষ্টির পূর্বাভাস। এটি অনুমান মাত্র।",
        f"{district['name']} te bonnar risk: {level} ({score}/100); "
        f"3 dine ~{rain_3d} mm brishti hote pare. Eta estimate matro.",
    )
    return _envelope(
        "get_flood_risk", lang, summary, data, source, labels,
        disclaimer=(
            "ESTIMATE ONLY: combines forecast rainfall, season and historical "
            "proneness. It is NOT an official flood warning - follow FFWC/BMD."
        ),
    )


# ---------------------------------------------------------------------------
# 7. Prayer times (Aladhan API, astronomical fallback)
# ---------------------------------------------------------------------------


def _format_time(hours: float) -> str:
    total_minutes = round((hours % 24) * 60) % (24 * 60)
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def _solar_prayer_times(lat: float, lng: float, day: date) -> dict[str, str]:
    """Astronomical approximation (Karachi convention: Fajr/Isha 18 deg,
    Hanafi Asr). Accurate to a few minutes; labelled as an approximation."""
    n = day.timetuple().tm_yday
    declination = math.radians(-23.44 * math.cos(math.radians(360 / 365 * (n + 10))))
    b = math.radians(360 / 365 * (n - 81))
    equation_of_time = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    # Bangladesh Standard Time meridian is 90E (UTC+6).
    solar_noon = 12 - (4 * (lng - 90) + equation_of_time) / 60
    lat_r = math.radians(lat)

    def hour_angle_hours(altitude_deg: float) -> float:
        cos_h = (
            math.sin(math.radians(altitude_deg))
            - math.sin(lat_r) * math.sin(declination)
        ) / (math.cos(lat_r) * math.cos(declination))
        cos_h = max(-1.0, min(1.0, cos_h))
        return math.degrees(math.acos(cos_h)) / 15

    sunrise = solar_noon - hour_angle_hours(-0.833)
    sunset = solar_noon + hour_angle_hours(-0.833)
    asr_altitude = math.degrees(
        math.atan(1 / (2 + math.tan(abs(lat_r - declination))))  # Hanafi factor 2
    )
    return {
        "Fajr": _format_time(solar_noon - hour_angle_hours(-18)),
        "Sunrise": _format_time(sunrise),
        "Dhuhr": _format_time(solar_noon + 0.05),
        "Asr": _format_time(solar_noon + hour_angle_hours(asr_altitude)),
        "Maghrib": _format_time(sunset + 0.02),
        "Isha": _format_time(solar_noon + hour_angle_hours(-18)),
    }


def get_prayer_times(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    city = _require_str(args, "city")
    date_str = _optional_str(args, "date")
    if date_str:
        try:
            day = date.fromisoformat(date_str)
        except ValueError as exc:
            raise ValueError("'date' must be YYYY-MM-DD") from exc
    else:
        day = now_dhaka().date()
    display, lat, lng = resolve_city(city)

    labels: list[str] = []
    # Aladhan method 1 = University of Islamic Sciences, Karachi
    # (Fajr/Isha 18 deg); school=1 selects Hanafi Asr, as used in BD.
    api_date = day.strftime("%d-%m-%Y")
    url = (
        f"https://api.aladhan.com/v1/timingsByCity/{api_date}?"
        + urllib.parse.urlencode(
            {"city": display, "country": "Bangladesh", "method": 1, "school": 1}
        )
    )
    try:
        payload = fetch_json(url)
        timings = (payload.get("data") or {}).get("timings") or {}
        times = {
            name: str(timings[name]).split(" ")[0]
            for name in ("Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha")
            if name in timings
        }
        if len(times) < 6:
            raise FetchError("unexpected Aladhan response")
        source = "Aladhan API (method 1: Univ. of Islamic Sciences, Karachi)"
        disclaimer = "Times follow the Karachi convention; local mosque times may differ slightly."
    except FetchError:
        times = _solar_prayer_times(lat, lng, day)
        labels = ["estimate", "offline-fallback"]
        source = "Astronomical approximation (Karachi convention, Hanafi Asr)"
        disclaimer = (
            "APPROXIMATION: computed from solar position (Fajr/Isha 18 deg, "
            "Hanafi Asr) because the API was unreachable; may differ from "
            "local mosque timetables by a few minutes."
        )
    data = {
        "city": display, "date": day.isoformat(), "timezone": "Asia/Dhaka",
        "method": "Karachi (Fajr/Isha 18°, Hanafi Asr)", "times": times,
    }
    summary = pick(
        lang,
        f"Prayer times in {display} on {day.isoformat()}: Fajr {times['Fajr']}, "
        f"Dhuhr {times['Dhuhr']}, Asr {times['Asr']}, Maghrib {times['Maghrib']}, "
        f"Isha {times['Isha']}.",
        f"{display}তে {day.isoformat()} তারিখের নামাজের সময়: ফজর {times['Fajr']}, "
        f"যোহর {times['Dhuhr']}, আসর {times['Asr']}, মাগরিব {times['Maghrib']}, "
        f"এশা {times['Isha']}।",
        f"{display} te {day.isoformat()} namajer somoy: Fajr {times['Fajr']}, "
        f"Dhuhr {times['Dhuhr']}, Asr {times['Asr']}, Maghrib {times['Maghrib']}, "
        f"Isha {times['Isha']}.",
    )
    return _envelope("get_prayer_times", lang, summary, data, source, labels, disclaimer)


# ---------------------------------------------------------------------------
# 8-12. Curated dataset tools
# ---------------------------------------------------------------------------


def get_exam_info(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    exam = _require_str(args, "exam").upper()
    if exam not in EXAM_INFO:
        raise ValueError(
            f"exam must be one of {', '.join(sorted(EXAM_INFO))}; got {exam!r}"
        )
    info = EXAM_INFO[exam]
    data = {"exam": exam, **info}
    summary = pick(
        lang,
        f"{exam} ({info['full_name']}): {info['typical_exam_months']}. "
        "Always check your official education board for the real routine.",
        f"{exam} ({info['full_name']}): {info['typical_exam_months']}। "
        "সঠিক রুটিনের জন্য শিক্ষা বোর্ডের অফিসিয়াল ওয়েবসাইট দেখুন।",
        f"{exam} ({info['full_name']}): {info['typical_exam_months']}. "
        "Sothik routine er jonno official education board er website check koro.",
    )
    return _envelope(
        "get_exam_info", lang, summary, data,
        source="BD Civic curated guidance dataset",
        labels=["sample", "guidance"],
        disclaimer=(
            "Generic guidance only - routines, syllabus and exam status change. "
            "Verify with your education board (educationboard.gov.bd) / school."
        ),
    )


def search_district(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    query = _require_str(args, "query")
    key = CITY_ALIASES.get(_normalize_place(query), _normalize_place(query))
    def rank(d: dict) -> int | None:
        if _normalize_place(d["name"]) == key:
            return 0
        if key in _normalize_place(d["name"]):
            return 1
        if key in _normalize_place(d["division"]):
            return 2
        if key in d["known_for"].lower():
            return 3
        return None

    districts = _merge_pack_items(
        DISTRICTS, _pack_data().get("districts", []), "name"
    )
    matches = sorted(
        (d for d in districts if rank(d) is not None),
        key=lambda d: (rank(d), d["name"]),
    )[:10]
    data = {"query": query, "match_count": len(matches), "matches": matches}
    if matches:
        first = matches[0]
        summary = pick(
            lang,
            f"Found {len(matches)} match(es). {first['name']} is in "
            f"{first['division']} Division, population ~{first['population_approx']:,}, "
            f"area ~{first['area_km2_approx']:,} km². Known for: {first['known_for']}.",
            f"{len(matches)}টি ফলাফল পাওয়া গেছে। {first['name']} "
            f"{first['division']} বিভাগে, জনসংখ্যা ~{first['population_approx']:,}।",
            f"{len(matches)} ta result paoa geche. {first['name']} "
            f"{first['division']} division e, population "
            f"~{first['population_approx']:,}. Known for: {first['known_for']}.",
        )
    else:
        summary = pick(
            lang,
            f"No district matched {query!r}. Try a district or division name.",
            f"{query!r} এর সাথে কোনো জেলা মেলেনি।",
            f"{query!r} diye kono district paoa jay nai. Onno naam try koro.",
        )
    return _envelope(
        "search_district", lang, summary, data,
        source="BD Civic 64-district dataset (2022 census approximations)",
        labels=["sample"],
        disclaimer=(
            "Population/area are rounded approximations based on the 2022 "
            "census, not official statistics."
        ),
    )


_EMERGENCY_CATEGORIES = {
    "police", "fire", "medical", "health", "women", "child",
    "govt", "government", "info", "corruption", "emergency", "utility",
    "ambulance",
}


def get_emergency_numbers(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    category = _optional_str(args, "category")
    emergency_numbers = _merge_pack_items(
        EMERGENCY_NUMBERS, _pack_data().get("emergency_numbers", []), "number"
    )
    note = ""
    if category:
        cat = category.lower()
        if cat not in _EMERGENCY_CATEGORIES:
            raise ValueError(
                "category must be one of: police, fire, medical, women, "
                f"child, govt, utility; got {category!r}"
            )
        if cat == "ambulance":
            cat = "medical"
        if cat == "utility":
            entries = [e for e in emergency_numbers if e["number"] in ("999", "333")]
            note = (
                "For electricity/gas/water faults contact your local utility "
                "company; call 999 if there is immediate danger (fire, gas leak)."
            )
        else:
            entries = [e for e in emergency_numbers if cat in e["categories"]]
    else:
        entries = list(emergency_numbers)
    data = {"category": category, "numbers": entries, "note": note}
    listed = "; ".join(f"{e['name']}: {e['number']}" for e in entries)
    summary = pick(
        lang,
        f"Emergency numbers: {listed}. In immediate danger call 999.",
        f"জরুরি নম্বর: {listed}। তাৎক্ষণিক বিপদে 999 এ কল করুন।",
        f"Emergency number: {listed}. Sathe sathe bipod hole 999 e call koro.",
    )
    return _envelope(
        "get_emergency_numbers", lang, summary, data,
        source="Widely published Bangladesh government hotlines (curated)",
        labels=["curated"],
        disclaimer=(
            "Verify numbers before relying on them; hotlines can change. "
            "For life-threatening emergencies call 999."
        ),
    )


def get_bus_routes_dhaka(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    from_q = _optional_str(args, "from")
    to_q = _optional_str(args, "to")
    query = _optional_str(args, "query")

    def contains(haystack: str, needle: str | None) -> bool:
        return needle is None or needle.lower() in haystack.lower()

    routes = []
    bus_routes = _merge_pack_items(
        BUS_ROUTES, _pack_data().get("bus_routes", []), "route"
    )
    for route in bus_routes:
        stops = [route["from"], *route["via"], route["to"]]
        if not contains(" ".join(stops), from_q):
            continue
        if not contains(" ".join(stops), to_q):
            continue
        if query and not contains(
            f"{route['route']} {' '.join(stops)}", query
        ):
            continue
        routes.append(route)
    data = {
        "filters": {"from": from_q, "to": to_q, "query": query},
        "route_count": len(routes),
        "routes": routes,
    }
    summary = pick(
        lang,
        f"Found {len(routes)} curated Dhaka bus route(s)"
        + (f"; e.g. {routes[0]['route']}: {routes[0]['from']} → {routes[0]['to']}."
           if routes else ". Try a major stop such as Farmgate, Gulistan or Mirpur-10."),
        f"{len(routes)}টি বাস রুট পাওয়া গেছে (কিউরেটেড তালিকা)।",
        f"{len(routes)} ta bus route paoa geche (curated list, verify kore nio).",
    )
    return _envelope(
        "get_bus_routes_dhaka", lang, summary, data,
        source="BD Civic curated Dhaka bus route sample",
        labels=["curated", "sample"],
        disclaimer=(
            "Curated sample only: bus routes, operators and stops change "
            "often and this is not an official BRTA list. Verify locally "
            "before travelling."
        ),
    )


def get_market_prices(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    item = _optional_str(args, "item")
    market_prices = _merge_pack_items(
        MARKET_PRICES, _pack_data().get("market_prices", []), "item"
    )
    if item:
        key = item.lower()
        prices = [
            p for p in market_prices
            if key in p["item"].lower()
            or any(key in alias.lower() or alias.lower() in key for alias in p["aliases"])
        ]
        if not prices:
            available = ", ".join(p["item"] for p in market_prices)
            raise ValueError(f"No sample price for {item!r}. Available: {available}")
    else:
        prices = list(market_prices)
    data = {"currency": "BDT", "items": prices}
    first = prices[0]
    summary = pick(
        lang,
        f"Sample market prices (BDT): {first['item']} ~{first['typical_bdt']} "
        f"per {first['unit']} (range {first['price_bdt_min']}-{first['price_bdt_max']}). "
        "Sample estimates, not live prices.",
        f"নমুনা বাজারদর (টাকা): {first['item']} ~{first['typical_bdt']} "
        f"প্রতি {first['unit']}। এটি লাইভ দাম নয়।",
        f"Sample bazar dor (BDT): {first['item']} ~{first['typical_bdt']} "
        f"per {first['unit']}. Eta live price na, estimate.",
    )
    return _envelope(
        "get_market_prices", lang, summary, data,
        source="BD Civic curated sample price ranges",
        labels=["sample", "estimate"],
        disclaimer=(
            "SAMPLE ESTIMATES, not live market data and not dated to today: "
            "real prices vary by market, quality and season. Check your local "
            "bazar / TCB price lists for current rates."
        ),
    )




# ---------------------------------------------------------------------------
# Smart Agent Tools (composite decision tools)
# ---------------------------------------------------------------------------

def _score_level(score: float) -> str:
    return ("low" if score < 30 else "moderate" if score < 55
            else "high" if score < 75 else "very high")


def _safe_call(fn, args: dict) -> dict | None:
    try:
        return fn(args)
    except Exception:
        return None


def plan_my_day(args: dict) -> dict:
    """Composite day plan: weather + AQI + load-shedding + prayer + traffic."""
    lang = normalize_lang(args.get("lang"))
    city = _require_str(args, "city")
    area = _optional_str(args, "area")
    weather = get_weather({"city": city, "lang": lang})
    w = weather["data"]
    aqi = _safe_call(get_air_quality, {"city": city, "lang": lang})
    load = _safe_call(get_load_shedding_risk, {"city": city, "lang": lang})
    prayer = _safe_call(get_prayer_times, {"city": city, "lang": lang})
    traffic = None
    traffic_area = area or ("Farmgate" if w["city"].lower() == "dhaka" else None)
    if traffic_area:
        traffic = _safe_call(get_traffic, {"area": traffic_area, "lang": lang})

    rain_prob = None
    if w.get("forecast"):
        rain_prob = w["forecast"][0].get("rain_probability_percent")
    recommendations: list[str] = []
    if rain_prob is not None and rain_prob >= 50:
        recommendations.append("Carry an umbrella/raincoat; rain is likely today.")
    if (w.get("temperature_c") or 0) >= 34:
        recommendations.append("Very hot: hydrate, avoid midday sun, light clothing.")
    if aqi and (aqi["data"].get("us_aqi") or 0) > 150:
        recommendations.append("Air is unhealthy: wear a mask outdoors, limit exertion.")
    if load and load["data"]["risk_score_0_100"] >= 55:
        recommendations.append(
            "Charge devices before the evening peak; load-shedding risk is elevated."
        )
    if traffic and traffic["data"]["level"] in ("heavy", "severe"):
        recommendations.append(
            f"Traffic around {traffic['data']['area']} is {traffic['data']['level']}; "
            "leave early or use metro rail."
        )
    if not recommendations:
        recommendations.append("Conditions look manageable; have a good day.")

    risk_parts = []
    if load:
        risk_parts.append(load["data"]["risk_score_0_100"])
    if aqi and aqi["data"].get("us_aqi") is not None:
        risk_parts.append(min(100, aqi["data"]["us_aqi"] / 3))
    if rain_prob is not None:
        risk_parts.append(rain_prob * 0.7)
    if traffic:
        risk_parts.append(traffic["data"]["congestion_index_0_1"] * 100)
    overall = round(sum(risk_parts) / len(risk_parts)) if risk_parts else 20
    level = _score_level(overall)

    timeline = []
    if prayer:
        times = prayer["data"]["times"]
        timeline = [
            {"time": times.get("Fajr"), "event": "Fajr"},
            {"time": (w["forecast"][0].get("sunrise") or "")[-5:] or None,
             "event": "Sunrise"},
            {"time": times.get("Dhuhr"), "event": "Dhuhr"},
            {"time": times.get("Asr"), "event": "Asr"},
            {"time": times.get("Maghrib"), "event": "Maghrib (sunset)"},
            {"time": times.get("Isha"), "event": "Isha"},
        ]
        timeline = [t for t in timeline if t["time"]]

    data = {
        "city": w["city"],
        "date": now_dhaka().date().isoformat(),
        "overall_risk_score_0_100": overall,
        "overall_risk_level": level,
        "weather": {k: w.get(k) for k in
                    ("temperature_c", "feels_like_c", "humidity_percent", "condition")},
        "rain_probability_percent": rain_prob,
        "air_quality": aqi["data"] if aqi else None,
        "load_shedding": load["data"] if load else None,
        "traffic": traffic["data"] if traffic else None,
        "prayer_times": prayer["data"]["times"] if prayer else None,
        "timeline": timeline,
        "recommendations": recommendations,
    }
    summary = pick(
        lang,
        f"Day plan for {w['city']}: {w['temperature_c']}°C, overall risk "
        f"{level} ({overall}/100). Top tip: {recommendations[0]}",
        f"{w['city']}র দিনের পরিকল্পনা: {w['temperature_c']}°C, সামগ্রিক ঝুঁকি "
        f"{level} ({overall}/100)। পরামর্শ: {recommendations[0]}",
        f"{w['city']} er day plan: {w['temperature_c']}°C, overall risk "
        f"{level} ({overall}/100). Top tip: {recommendations[0]}",
    )
    labels = sorted(set(weather["labels"]) | {"estimate"})
    return _envelope(
        "plan_my_day", lang, summary, data,
        source="BD Civic Smart Agent composite (weather/AQI/load-shedding/prayer/traffic)",
        labels=labels,
        disclaimer=(
            "Composite estimate combining live weather/AQI where available with "
            "labelled estimate/simulated inputs; not an official advisory."
        ),
    )


def is_safe_to_travel(args: dict) -> dict:
    """Travel safety verdict between two places (weather/flood/traffic)."""
    lang = normalize_lang(args.get("lang"))
    from_city = _require_str(args, "from_city")
    to_city = _require_str(args, "to_city")
    dest_weather = get_weather({"city": to_city, "lang": lang})
    origin_weather = _safe_call(get_weather, {"city": from_city, "lang": lang})
    flood = _safe_call(get_flood_risk, {"district": to_city, "lang": lang})
    route = None
    from_area = _optional_str(args, "from_area")
    to_area = _optional_str(args, "to_area")
    if from_area and to_area:
        route = _safe_call(
            plan_route_dhaka,
            {"from_area": from_area, "to_area": to_area, "lang": lang},
        )

    factors: list[dict] = []
    score = 10.0
    rain_prob = None
    if dest_weather["data"].get("forecast"):
        rain_prob = dest_weather["data"]["forecast"][0].get(
            "rain_probability_percent"
        )
    if rain_prob is not None:
        score += rain_prob * 0.35
        factors.append({"factor": "rain_probability_percent", "value": rain_prob})
    if flood:
        score += flood["data"]["risk_score_0_100"] * 0.45
        factors.append(
            {"factor": "flood_risk_score", "value": flood["data"]["risk_score_0_100"]}
        )
    condition = str(dest_weather["data"].get("condition", "")).lower()
    if "thunderstorm" in condition or "heavy rain" in condition:
        score += 20
        factors.append({"factor": "severe_weather", "value": condition})
    if route:
        eta = route["data"].get("eta_minutes") or 0
        score += min(15, eta / 6)
        factors.append({"factor": "dhaka_route_eta_minutes", "value": eta})
    score = max(2, min(97, round(score)))
    verdict = "safe" if score < 35 else "caution" if score < 65 else "avoid"
    advice = {
        "safe": "Travel looks fine; still check official weather bulletins.",
        "caution": "Travel with care: allow extra time, avoid flooded/low roads, "
                   "keep emergency numbers (999) handy.",
        "avoid": "Consider postponing: conditions look risky. Follow BMD/FFWC "
                 "bulletins and local administration advice.",
    }[verdict]
    data = {
        "from_city": origin_weather["data"]["city"] if origin_weather else from_city,
        "to_city": dest_weather["data"]["city"],
        "verdict": verdict,
        "risk_score_0_100": score,
        "risk_level": _score_level(score),
        "factors": factors,
        "destination_weather": dest_weather["data"],
        "flood_risk": flood["data"] if flood else None,
        "dhaka_route": route["data"] if route else None,
        "advice": advice,
        "emergency_number": "999",
    }
    summary = pick(
        lang,
        f"Travel {data['from_city']} → {data['to_city']}: {verdict} "
        f"(risk {score}/100). {advice}",
        f"{data['from_city']} থেকে {data['to_city']} যাত্রা: {verdict} "
        f"(ঝুঁকি {score}/100)। {advice}",
        f"{data['from_city']} theke {data['to_city']} travel: {verdict} "
        f"(risk {score}/100). {advice}",
    )
    return _envelope(
        "is_safe_to_travel", lang, summary, data,
        source="BD Civic Smart Agent composite (weather/flood/traffic estimates)",
        labels=["estimate"],
        disclaimer=(
            "Estimate only, not an official travel advisory. For flood/storm "
            "safety follow BMD (bmd.gov.bd) and FFWC (ffwc.gov.bd)."
        ),
    )


def farmer_advisory(args: dict) -> dict:
    """Farmer advisory: weather + flood + sample market prices + actions."""
    lang = normalize_lang(args.get("lang"))
    district = _require_str(args, "district")
    crop = _optional_str(args, "crop")
    weather = get_weather({"city": district, "lang": lang})
    w = weather["data"]
    flood = _safe_call(get_flood_risk, {"district": district, "lang": lang})
    prices = _safe_call(get_market_prices, {"lang": lang})
    rain_prob = None
    rain_mm = None
    if w.get("forecast"):
        rain_prob = w["forecast"][0].get("rain_probability_percent")
        rain_mm = w["forecast"][0].get("rain_mm")

    actions: list[str] = []
    if rain_prob is not None and rain_prob >= 60:
        actions.append(
            "Rain likely: delay fertilizer/pesticide spraying until after rain; "
            "ensure field drainage channels are clear."
        )
    elif rain_prob is not None and rain_prob <= 20:
        actions.append(
            "Dry spell likely: plan irrigation, preferably early morning/evening "
            "to reduce evaporation."
        )
    if (w.get("temperature_c") or 0) >= 34:
        actions.append("Heat stress risk: extra water for livestock, shade for seedlings.")
    if flood and flood["data"]["risk_score_0_100"] >= 55:
        actions.append(
            "Flood risk elevated: harvest mature crops early if possible, move "
            "seeds/fertilizer and livestock to higher ground."
        )
    if crop and crop.lower() in ("rice", "paddy", "ধান", "dhan"):
        actions.append(
            "Paddy: maintain 2-5 cm standing water in vegetative stage; "
            "watch for blast disease in humid weather."
        )
    if not actions:
        actions.append("Normal field work can continue; monitor weather daily.")

    relevant_prices = []
    if prices:
        wanted = ("rice", "onion", "potato", "egg", "fertilizer")
        relevant_prices = [
            p for p in prices["data"]["items"]
            if any(k in p["item"].lower() for k in wanted)
        ][:5]
    score = 20
    if flood:
        score = round((score + flood["data"]["risk_score_0_100"]) / 2)
    if rain_prob is not None:
        score = round((score + rain_prob) / 2)
    data = {
        "district": w["city"],
        "crop": crop,
        "risk_score_0_100": score,
        "risk_level": _score_level(score),
        "weather": {k: w.get(k) for k in
                    ("temperature_c", "humidity_percent", "condition")},
        "rain_probability_percent": rain_prob,
        "forecast_rain_mm_today": rain_mm,
        "flood_risk": flood["data"] if flood else None,
        "sample_market_prices": relevant_prices,
        "recommended_actions": actions,
    }
    summary = pick(
        lang,
        f"Farmer advisory for {w['city']}"
        + (f" ({crop})" if crop else "")
        + f": risk {_score_level(score)} ({score}/100). {actions[0]}",
        f"{w['city']}র কৃষি পরামর্শ: ঝুঁকি {_score_level(score)} ({score}/100)। "
        f"{actions[0]}",
        f"{w['city']} er farmer advisory"
        + (f" ({crop})" if crop else "")
        + f": risk {_score_level(score)} ({score}/100). {actions[0]}",
    )
    return _envelope(
        "farmer_advisory", lang, summary, data,
        source="BD Civic Smart Agent composite (weather/flood/sample prices)",
        labels=["estimate", "sample"],
        disclaimer=(
            "General guidance from weather/flood estimates and SAMPLE prices; "
            "not a substitute for local agriculture officers (DAE) or BMD/FFWC "
            "bulletins."
        ),
    )


def exam_day_assistant(args: dict) -> dict:
    """Exam-day plan: exam guidance + weather + traffic + checklist."""
    lang = normalize_lang(args.get("lang"))
    exam = _require_str(args, "exam")
    city = _optional_str(args, "city") or "Dhaka"
    area = _optional_str(args, "area")
    info = get_exam_info({"exam": exam, "lang": lang})
    weather = _safe_call(get_weather, {"city": city, "lang": lang})
    traffic = None
    traffic_area = area or ("Farmgate" if city.lower() == "dhaka" else None)
    if traffic_area:
        traffic = _safe_call(get_traffic, {"area": traffic_area, "lang": lang})
    load = _safe_call(get_load_shedding_risk, {"city": city, "lang": lang})

    leave_early = 30
    if traffic:
        leave_early += round(traffic["data"]["congestion_index_0_1"] * 45)
    rain_prob = None
    if weather and weather["data"].get("forecast"):
        rain_prob = weather["data"]["forecast"][0].get("rain_probability_percent")
        if rain_prob is not None and rain_prob >= 50:
            leave_early += 20
    checklist = [
        "Admit card + registration card (originals)",
        "2-3 black ballpoint pens, pencil, eraser, scale, calculator if allowed",
        "Water bottle and light breakfast",
        "Reach the centre at least 30 minutes before the exam",
        "Mobile phone: check centre rules - usually not allowed inside",
    ]
    if rain_prob is not None and rain_prob >= 50:
        checklist.append("Umbrella/raincoat and a plastic folder for documents (rain likely)")
    if load and load["data"]["risk_score_0_100"] >= 55:
        checklist.append("Charge phone/torch tonight; load-shedding risk is elevated")

    score = 25
    if traffic:
        score = round((score + traffic["data"]["congestion_index_0_1"] * 100) / 2)
    if rain_prob is not None:
        score = round((score + rain_prob) / 2)
    data = {
        "exam": info["data"]["exam"],
        "city": city,
        "risk_score_0_100": score,
        "risk_level": _score_level(score),
        "leave_early_minutes": leave_early,
        "exam_info": info["data"],
        "weather": weather["data"] if weather else None,
        "traffic": traffic["data"] if traffic else None,
        "load_shedding": load["data"] if load else None,
        "checklist": checklist,
    }
    summary = pick(
        lang,
        f"{info['data']['exam']} exam-day plan for {city}: leave ~{leave_early} "
        f"minutes earlier than usual; risk {_score_level(score)} ({score}/100). "
        "Verify the routine with your official board.",
        f"{city}তে {info['data']['exam']} পরীক্ষার দিনের পরিকল্পনা: স্বাভাবিকের "
        f"চেয়ে ~{leave_early} মিনিট আগে বের হোন। রুটিন বোর্ড থেকে যাচাই করুন।",
        f"{city} te {info['data']['exam']} exam-day plan: normal er cheye "
        f"~{leave_early} min age ber how. Routine official board theke verify koro.",
    )
    return _envelope(
        "exam_day_assistant", lang, summary, data,
        source="BD Civic Smart Agent composite (exam guidance/weather/traffic)",
        labels=["estimate", "guidance"],
        disclaimer=(
            "Guidance only: exam routines and centre rules change - always "
            "verify with your education board and admit card."
        ),
    )


# ---------------------------------------------------------------------------
# Alert tools (rules engine in alerts.py)
# ---------------------------------------------------------------------------

def check_alerts_tool(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    from .alerts import check_alerts

    deliver = bool(args.get("deliver", False))
    rules = args.get("rules")
    if rules is not None and not isinstance(rules, list):
        raise ValueError("'rules' must be a list of alert rule objects")
    result = check_alerts(deliver=deliver, rules=rules)
    triggered = result.get("triggered") or [
        r for r in result.get("results", []) if r.get("triggered")
    ]
    summary = pick(
        lang,
        f"Checked {result.get('checked', 0)} alert rule(s); "
        f"{len(triggered)} triggered.",
        f"{result.get('checked', 0)}টি অ্যালার্ট নিয়ম যাচাই করা হয়েছে; "
        f"{len(triggered)}টি ট্রিগার হয়েছে।",
        f"{result.get('checked', 0)} ta alert rule check kora hoyeche; "
        f"{len(triggered)} ta trigger hoyeche.",
    )
    return _envelope(
        "check_alerts", lang, summary, result,
        source="BD Civic alert rules engine (local SQLite subscriptions)",
        labels=["estimate"],
        disclaimer=(
            "Alerts evaluate estimate/simulated inputs where labelled; they are "
            "not official warnings. Follow BMD/FFWC for safety decisions."
        ),
    )


def subscribe_alert_tool(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    from .alerts import create_subscription

    threshold = args.get("threshold")
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
        raise ValueError("'threshold' is required and must be a number")
    sub = create_subscription(
        metric=_require_str(args, "metric"),
        place=_require_str(args, "place"),
        threshold=float(threshold),
        operator=_optional_str(args, "operator") or ">=",
        channel=_optional_str(args, "channel") or "none",
        target=_optional_str(args, "target") or "",
        lang=lang,
    )
    summary = pick(
        lang,
        f"Alert subscription #{sub['id']} created: {sub['metric']} for "
        f"{sub['place']} {sub['operator']} {sub['threshold']} via {sub['channel']}.",
        f"অ্যালার্ট সাবস্ক্রিপশন #{sub['id']} তৈরি হয়েছে: {sub['place']}র জন্য "
        f"{sub['metric']} {sub['operator']} {sub['threshold']}।",
        f"Alert subscription #{sub['id']} banano hoyeche: {sub['place']} er "
        f"{sub['metric']} {sub['operator']} {sub['threshold']} via {sub['channel']}.",
    )
    return _envelope(
        "subscribe_alert", lang, summary, {"subscription": sub},
        source="BD Civic alert rules engine (local SQLite subscriptions)",
        labels=[],
        disclaimer="Stored locally only; run check_alerts to evaluate/deliver.",
        is_live=False,
        confidence=1.0,
    )


def list_alert_subscriptions_tool(args: dict) -> dict:
    lang = normalize_lang(args.get("lang"))
    from .alerts import list_subscriptions

    subs = list_subscriptions()
    summary = pick(
        lang,
        f"{len(subs)} alert subscription(s) stored locally.",
        f"স্থানীয়ভাবে {len(subs)}টি অ্যালার্ট সাবস্ক্রিপশন আছে।",
        f"Local e {len(subs)} ta alert subscription ache.",
    )
    return _envelope(
        "list_alert_subscriptions", lang, summary,
        {"count": len(subs), "subscriptions": subs},
        source="BD Civic alert rules engine (local SQLite subscriptions)",
        labels=[],
        disclaimer="Local data only; targets may contain webhook URLs/chat IDs.",
        is_live=False,
        confidence=1.0,
    )


# ---------------------------------------------------------------------------
# Community data packs (optional, env BD_CIVIC_DATA_PACKS)
# ---------------------------------------------------------------------------

def _pack_data() -> dict:
    """Merged community data-pack content; empty dict when no packs set."""
    try:
        from .datapacks import load_packs

        return load_packs()
    except Exception:
        return {}


def _merge_pack_items(builtin: list[dict], pack_items: list[dict], key: str) -> list[dict]:
    """Pack entries override builtin entries with the same key value."""
    merged = {str(item.get(key, "")).lower(): item for item in builtin}
    for item in pack_items or []:
        merged[str(item.get(key, "")).lower()] = item
    return list(merged.values())

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_LANG_SCHEMA = {
    "type": "string",
    "enum": list(LANGS),
    "default": "en",
    "description": "Response language: en, bn (Bangla script) or banglish",
}


def _schema(properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "object",
        "properties": {**properties, "lang": _LANG_SCHEMA},
        "required": required or [],
        "additionalProperties": False,
    }


def _str(description: str) -> dict:
    return {"type": "string", "description": description}


TOOLS: dict[str, dict[str, Any]] = {
    "get_weather": {
        "description": "Current weather and 3-day forecast for a Bangladesh "
                       "city/district (Open-Meteo, seasonal estimate offline).",
        "inputSchema": _schema({"city": _str("City or district, e.g. Dhaka")}, ["city"]),
        "handler": get_weather,
    },
    "get_air_quality": {
        "description": "Air quality (PM2.5, PM10, US AQI) and health advice for a "
                       "Bangladesh city (Open-Meteo, seasonal estimate offline).",
        "inputSchema": _schema({"city": _str("City or district, e.g. Dhaka")}, ["city"]),
        "handler": get_air_quality,
    },
    "get_load_shedding_risk": {
        "description": "Weather-driven load-shedding (power cut) risk estimate for a "
                       "city. Estimate only, not an official schedule.",
        "inputSchema": _schema({"city": _str("City or district, e.g. Dhaka")}, ["city"]),
        "handler": get_load_shedding_risk,
    },
    "get_traffic": {
        "description": "Simulated current traffic congestion for one of 32 Dhaka areas.",
        "inputSchema": _schema(
            {"area": _str("Dhaka area, e.g. Farmgate, Mirpur-10, Gulshan")}, ["area"]
        ),
        "handler": get_traffic,
    },
    "plan_route_dhaka": {
        "description": "Plan a route between two Dhaka areas with congestion-weighted "
                       "ETA, distance, via points and an alternative (simulated).",
        "inputSchema": _schema(
            {"from_area": _str("Start area"), "to_area": _str("Destination area")},
            ["from_area", "to_area"],
        ),
        "handler": plan_route_dhaka,
    },
    "get_flood_risk": {
        "description": "Flood risk estimate for a district from forecast rainfall, "
                       "monsoon season and historical proneness. Not an official warning.",
        "inputSchema": _schema(
            {"district": _str("District name, e.g. Sunamganj")}, ["district"]
        ),
        "handler": get_flood_risk,
    },
    "get_prayer_times": {
        "description": "Islamic prayer times for a Bangladesh city (Aladhan API, "
                       "Karachi convention; astronomical approximation offline).",
        "inputSchema": _schema(
            {
                "city": _str("City or district, e.g. Dhaka"),
                "date": _str("Optional date YYYY-MM-DD (default today, Asia/Dhaka)"),
            },
            ["city"],
        ),
        "handler": get_prayer_times,
    },
    "get_exam_info": {
        "description": "Generic guidance for SSC/HSC/JSC/PSC public exams: typical "
                       "months, subjects, tips. Verify with the official board.",
        "inputSchema": _schema(
            {"exam": {"type": "string", "enum": ["SSC", "HSC", "JSC", "PSC"],
                      "description": "Exam name"}},
            ["exam"],
        ),
        "handler": get_exam_info,
    },
    "search_district": {
        "description": "Search Bangladesh's 64 districts by name, division or keyword; "
                       "returns division, approx population/area and what it is known for.",
        "inputSchema": _schema({"query": _str("District, division or keyword")}, ["query"]),
        "handler": search_district,
    },
    "get_emergency_numbers": {
        "description": "Bangladesh emergency/government hotline numbers, optionally "
                       "filtered by category (police/fire/medical/women/child/govt/utility).",
        "inputSchema": _schema(
            {"category": {"type": "string",
                          "enum": ["police", "fire", "medical", "women", "child",
                                   "govt", "utility"],
                          "description": "Optional category filter"}}
        ),
        "handler": get_emergency_numbers,
    },
    "get_bus_routes_dhaka": {
        "description": "Search curated Dhaka bus routes by from/to stops or keyword. "
                       "Sample data - verify locally.",
        "inputSchema": _schema(
            {
                "from": _str("Optional start stop/area"),
                "to": _str("Optional destination stop/area"),
                "query": _str("Optional keyword (route name or stop)"),
            }
        ),
        "handler": get_bus_routes_dhaka,
    },
    "get_market_prices": {
        "description": "Sample essential-commodity price ranges in BDT (rice, egg, "
                       "onion, oil, etc.). Sample estimates, not live prices.",
        "inputSchema": _schema(
            {"item": _str("Optional item name, e.g. rice, egg, onion (omit for all)")}
        ),
        "handler": get_market_prices,
    },
    "plan_my_day": {
        "description": "Smart Agent: composite day plan for a city - weather, air "
                       "quality, load-shedding risk, prayer times, traffic, "
                       "timeline and recommendations with an overall risk score.",
        "inputSchema": _schema(
            {"city": _str("City or district, e.g. Dhaka"),
             "area": _str("Optional Dhaka area for traffic, e.g. Farmgate")},
            ["city"],
        ),
        "handler": plan_my_day,
    },
    "is_safe_to_travel": {
        "description": "Smart Agent: travel safety verdict (safe/caution/avoid) "
                       "between two places from weather, flood risk and optional "
                       "Dhaka route ETA.",
        "inputSchema": _schema(
            {"from_city": _str("Origin city/district"),
             "to_city": _str("Destination city/district"),
             "from_area": _str("Optional Dhaka start area"),
             "to_area": _str("Optional Dhaka destination area")},
            ["from_city", "to_city"],
        ),
        "handler": is_safe_to_travel,
    },
    "farmer_advisory": {
        "description": "Smart Agent: farmer advisory for a district - weather, "
                       "flood risk, sample market prices and field actions.",
        "inputSchema": _schema(
            {"district": _str("District name, e.g. Rangpur"),
             "crop": _str("Optional crop, e.g. rice/paddy")},
            ["district"],
        ),
        "handler": farmer_advisory,
    },
    "exam_day_assistant": {
        "description": "Smart Agent: exam-day plan (SSC/HSC/JSC/PSC) with weather, "
                       "traffic, leave-early minutes and a checklist.",
        "inputSchema": _schema(
            {"exam": {"type": "string", "enum": ["SSC", "HSC", "JSC", "PSC"],
                      "description": "Exam name"},
             "city": _str("Optional city (default Dhaka)"),
             "area": _str("Optional Dhaka area for traffic")},
            ["exam"],
        ),
        "handler": exam_day_assistant,
    },
    "check_alerts": {
        "description": "Evaluate alert subscriptions (flood/load-shedding/AQI/"
                       "temperature/traffic thresholds); optionally deliver "
                       "triggered alerts via webhook/Telegram.",
        "inputSchema": _schema(
            {"deliver": {"type": "boolean", "default": False,
                         "description": "Deliver triggered alerts"},
             "rules": {"type": "array", "items": {"type": "object"},
                       "description": "Optional inline rules instead of stored subscriptions"}}
        ),
        "handler": check_alerts_tool,
    },
    "subscribe_alert": {
        "description": "Create a local alert subscription: metric + place + "
                       "threshold, delivered via webhook/Telegram/none on check.",
        "inputSchema": _schema(
            {"metric": {"type": "string",
                        "enum": ["flood_risk", "load_shedding_risk", "aqi",
                                 "temperature_c", "traffic_congestion"],
                        "description": "Metric to watch"},
             "place": _str("City/district (or Dhaka area for traffic)"),
             "threshold": {"type": "number", "description": "Threshold value"},
             "operator": {"type": "string", "enum": [">=", ">", "<=", "<"],
                          "default": ">="},
             "channel": {"type": "string",
                         "enum": ["webhook", "telegram", "none"], "default": "none"},
             "target": _str("Webhook URL or Telegram chat ID")},
            ["metric", "place", "threshold"],
        ),
        "handler": subscribe_alert_tool,
    },
    "list_alert_subscriptions": {
        "description": "List locally stored alert subscriptions.",
        "inputSchema": _schema({}),
        "handler": list_alert_subscriptions_tool,
    }
}


def _custom_pack_tools() -> dict[str, dict]:
    """Custom tools contributed by community data packs (name -> spec)."""
    custom: dict[str, dict] = {}
    for tool in _pack_data().get("custom_tools", []) or []:
        name = tool.get("name")
        if isinstance(name, str) and name not in TOOLS and name not in custom:
            custom[name] = tool
    return custom


def list_tools() -> list[dict]:
    """Return MCP tool descriptors for every registered tool."""
    tools = [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["inputSchema"],
        }
        for name, spec in TOOLS.items()
    ]
    for name, tool in _custom_pack_tools().items():
        tools.append(
            {
                "name": name,
                "description": tool.get(
                    "description", "Community data-pack tool"
                ),
                "inputSchema": _schema({}),
            }
        )
    return tools


def call_tool(name: str, arguments: dict | None = None) -> dict:
    """Run tool ``name`` with ``arguments`` and return its result envelope.

    Raises ValueError for unknown tools or invalid input.
    """
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ValueError("tool arguments must be an object")
    if name not in TOOLS:
        custom = _custom_pack_tools().get(name)
        if custom is None:
            available = sorted(set(TOOLS) | set(_custom_pack_tools()))
            raise ValueError(
                f"Unknown tool {name!r}. Available tools: {', '.join(available)}"
            )
        lang = normalize_lang(arguments.get("lang"))
        result = _envelope(
            name,
            lang,
            str(custom.get("summary") or custom.get("description") or name),
            custom.get("data") if isinstance(custom.get("data"), dict) else {},
            source="Community data pack (BD_CIVIC_DATA_PACKS)",
            labels=["community-data-pack", "sample"],
            disclaimer=(
                "Community-contributed data-pack content; verify before "
                "relying on it."
            ),
        )
        json.dumps(result)
        return result
    result = TOOLS[name]["handler"](dict(arguments))
    json.dumps(result)  # guarantee JSON-serializability for transports
    return result
