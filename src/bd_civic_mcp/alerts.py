"""Threshold alerts for BD Civic MCP: subscriptions, evaluation, delivery.

Zero-dependency (stdlib ``sqlite3`` + ``urllib`` only), matching the rest of
the core package. This module is deliberately independent of the MCP/API/CLI
layers: the parent integration wires it up as tools
(``check_alerts`` / ``subscribe_alert`` / ``list_alert_subscriptions``), CLI
(``bd-civic alerts add|list|check``) and API routes (``/api/alerts/*``).
See ``docs/ALERTS.md``.

Honesty note: alert values come from the existing tool handlers, several of
which are *estimates/simulations* (flood risk, load-shedding risk, traffic)
or fall back to seasonal estimates offline. The handlers' ``labels`` are
propagated as ``source_labels`` on every evaluation and delivery payload so
consumers never mistake an estimate for an official warning. Alerts are
**not** official warnings — for floods follow FFWC/BMD, for power follow
your distribution company / PDB notices.

Storage: SQLite at ``$BD_CIVIC_ALERTS_DB`` or ``~/.bd-civic-mcp/alerts.db``.
Every public function accepts ``db_path=`` to override (tests use a tmp file).

Delivery channels:

* ``webhook`` — POSTs a JSON payload to the subscription ``target`` URL via
  :func:`post_json` (module-level, so tests can monkeypatch it).
* ``telegram`` — ``target`` is a Telegram ``chat_id``. The message is sent
  only when ``BD_CIVIC_TELEGRAM_BOT_TOKEN`` is set in the environment (the
  token is never hardcoded, stored, logged or returned). Without a token,
  delivery returns status ``"telegram_payload_ready"`` with the exact
  payload that *would* be sent, so callers can inspect/forward it.
* ``none`` — evaluate only; delivery is reported as ``"skipped"``.

Delivery failures are captured in the returned dict, never raised.
"""

from __future__ import annotations

import html
import json
import math
import os
import sqlite3
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .i18n import normalize_lang, pick

__all__ = [
    "METRICS",
    "OPERATORS",
    "CHANNELS",
    "default_db_path",
    "create_subscription",
    "list_subscriptions",
    "delete_subscription",
    "set_enabled",
    "evaluate_rule",
    "check_alerts",
    "deliver_alert",
    "build_webhook_payload",
    "build_telegram_payload",
    "post_json",
]

#: metric -> (tool handler name, handler arg name, data key holding the value,
#:            (min_threshold, max_threshold), human unit description)
_METRIC_SPECS: dict[str, tuple[str, str, str, tuple[float, float], str]] = {
    "flood_risk": (
        "get_flood_risk", "district", "risk_score_0_100", (0, 100),
        "flood risk score (0-100, estimate)",
    ),
    "load_shedding_risk": (
        "get_load_shedding_risk", "city", "risk_score_0_100", (0, 100),
        "load-shedding risk score (0-100, estimate)",
    ),
    "aqi": (
        "get_air_quality", "city", "us_aqi", (0, 1000),
        "US AQI",
    ),
    "temperature_c": (
        "get_weather", "city", "temperature_c", (-20, 60),
        "temperature in °C",
    ),
    "traffic_congestion": (
        "get_traffic", "area", "congestion_index_0_1", (0, 1),
        "Dhaka traffic congestion index (0-1, simulated)",
    ),
}

METRICS = tuple(_METRIC_SPECS)
OPERATORS = (">=", ">", "<=", "<", "==", "!=")
CHANNELS = ("webhook", "telegram", "none")

_ENV_DB = "BD_CIVIC_ALERTS_DB"
_ENV_TELEGRAM_TOKEN = "BD_CIVIC_TELEGRAM_BOT_TOKEN"
_DEFAULT_DB = Path.home() / ".bd-civic-mcp" / "alerts.db"
_USER_AGENT = "bd-civic-mcp/alerts (+https://github.com/Tashin90/bd-civic-mcp)"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metric TEXT NOT NULL,
    place TEXT NOT NULL,
    threshold REAL NOT NULL,
    operator TEXT NOT NULL DEFAULT '>=',
    channel TEXT NOT NULL DEFAULT 'webhook',
    target TEXT NOT NULL DEFAULT '',
    lang TEXT NOT NULL DEFAULT 'en',
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_checked_at TEXT,
    last_triggered_at TEXT
)
"""


# ---------------------------------------------------------------------------
# Storage plumbing
# ---------------------------------------------------------------------------


def default_db_path() -> Path:
    """Resolve the alerts DB path: ``$BD_CIVIC_ALERTS_DB`` or the default."""
    env = os.environ.get(_ENV_DB, "").strip()
    return Path(env).expanduser() if env else _DEFAULT_DB


def _resolve_db_path(db_path: str | os.PathLike | None) -> Path:
    if db_path is None:
        return default_db_path()
    return Path(db_path).expanduser()


def _connect(db_path: str | os.PathLike | None = None) -> sqlite3.Connection:
    path = _resolve_db_path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    return conn


def _row_to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["enabled"] = bool(data["enabled"])
    return data


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _validate_rule_fields(
    metric: Any,
    place: Any,
    threshold: Any,
    operator: Any,
    channel: Any,
    target: Any,
    lang: Any,
) -> dict:
    """Validate/normalize rule fields; raise ValueError with a clear message."""
    if not isinstance(metric, str) or metric.strip().lower() not in _METRIC_SPECS:
        raise ValueError(
            f"metric must be one of {', '.join(METRICS)}; got {metric!r}"
        )
    metric = metric.strip().lower()

    if not isinstance(place, str) or not place.strip():
        raise ValueError("'place' is required and must be a non-empty string")
    place = place.strip()

    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        # Accept numeric strings (CLI/API query params arrive as strings).
        try:
            threshold = float(str(threshold).strip())
        except (TypeError, ValueError):
            raise ValueError(
                f"'threshold' must be a number; got {threshold!r}"
            ) from None
    threshold = float(threshold)
    if not math.isfinite(threshold):
        raise ValueError(f"'threshold' must be finite; got {threshold!r}")
    _, _, _, (low, high), unit = _METRIC_SPECS[metric]
    if not low <= threshold <= high:
        raise ValueError(
            f"threshold for {metric} ({unit}) must be between {low} and "
            f"{high}; got {threshold}"
        )

    if operator not in OPERATORS:
        raise ValueError(
            f"operator must be one of {', '.join(OPERATORS)}; got {operator!r}"
        )

    if not isinstance(channel, str) or channel.strip().lower() not in CHANNELS:
        raise ValueError(
            f"channel must be one of {', '.join(CHANNELS)}; got {channel!r}"
        )
    channel = channel.strip().lower()

    if target is None:
        target = ""
    if not isinstance(target, (str, int)):
        raise ValueError("'target' must be a string")
    target = str(target).strip()

    if channel == "webhook":
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(
                "channel 'webhook' requires 'target' to be an http(s) URL; "
                f"got {target!r}"
            )
    elif channel == "telegram" and not target:
        raise ValueError(
            "channel 'telegram' requires 'target' to be a Telegram chat_id"
        )

    return {
        "metric": metric,
        "place": place,
        "threshold": threshold,
        "operator": operator,
        "channel": channel,
        "target": target,
        "lang": normalize_lang(lang),  # raises ValueError on a bad lang
    }


# ---------------------------------------------------------------------------
# Subscription CRUD
# ---------------------------------------------------------------------------


def create_subscription(
    metric: str,
    place: str,
    threshold: float,
    operator: str = ">=",
    channel: str = "webhook",
    target: str = "",
    lang: str = "en",
    db_path: str | os.PathLike | None = None,
) -> dict:
    """Create an enabled subscription and return it as a dict (with ``id``).

    Raises ``ValueError`` for an unknown metric/operator/channel/lang, a
    non-numeric or out-of-range threshold, or a missing/invalid target
    (webhook needs an http(s) URL, telegram needs a chat_id).
    """
    fields = _validate_rule_fields(
        metric, place, threshold, operator, channel, target, lang
    )
    with _connect(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO subscriptions "
            "(metric, place, threshold, operator, channel, target, lang, "
            " enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
            (
                fields["metric"], fields["place"], fields["threshold"],
                fields["operator"], fields["channel"], fields["target"],
                fields["lang"], _now_iso(),
            ),
        )
        row = conn.execute(
            "SELECT * FROM subscriptions WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return _row_to_dict(row)


def list_subscriptions(
    db_path: str | os.PathLike | None = None,
    *,
    enabled_only: bool = False,
) -> list[dict]:
    """Return all subscriptions (oldest first), optionally only enabled ones."""
    query = "SELECT * FROM subscriptions"
    if enabled_only:
        query += " WHERE enabled = 1"
    query += " ORDER BY id"
    with _connect(db_path) as conn:
        rows = conn.execute(query).fetchall()
    return [_row_to_dict(row) for row in rows]


def delete_subscription(
    subscription_id: int,
    db_path: str | os.PathLike | None = None,
) -> bool:
    """Delete a subscription by id. Returns True if a row was deleted."""
    with _connect(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM subscriptions WHERE id = ?", (subscription_id,)
        )
    return cursor.rowcount > 0


def set_enabled(
    subscription_id: int,
    enabled: bool,
    db_path: str | os.PathLike | None = None,
) -> dict | None:
    """Enable/disable a subscription; return the updated dict or None."""
    with _connect(db_path) as conn:
        cursor = conn.execute(
            "UPDATE subscriptions SET enabled = ? WHERE id = ?",
            (1 if enabled else 0, subscription_id),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT * FROM subscriptions WHERE id = ?", (subscription_id,)
        ).fetchone()
    return _row_to_dict(row)


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------


def _compare(value: float, operator: str, threshold: float) -> bool:
    if operator == ">=":
        return value >= threshold
    if operator == ">":
        return value > threshold
    if operator == "<=":
        return value <= threshold
    if operator == "<":
        return value < threshold
    if operator == "==":
        return value == threshold
    return value != threshold  # "!="


def evaluate_rule(rule: dict) -> dict:
    """Evaluate one rule dict against the current tool-handler value.

    ``rule`` needs ``metric``, ``place`` and ``threshold``; ``operator``
    (default ``">="``), ``channel``/``target``/``lang``/``id`` are optional
    and carried through. Tool handlers are imported lazily from
    :mod:`bd_civic_mcp.tools` so this module has no import cycle and tests
    can monkeypatch the handlers.

    Returns ``{metric, place, value, threshold, operator, triggered,
    summary, source_labels, ...}`` where ``source_labels`` are the handler
    envelope's honesty labels (e.g. ``["estimate", "simulated"]``).
    Raises ``ValueError`` for an invalid rule or unknown place.
    """
    if not isinstance(rule, dict):
        raise ValueError(f"rule must be an object/dict; got {type(rule).__name__}")
    fields = _validate_rule_fields(
        rule.get("metric"),
        rule.get("place"),
        rule.get("threshold"),
        rule.get("operator", ">="),
        rule.get("channel", "none"),
        rule.get("target", ""),
        rule.get("lang", "en"),
    )
    handler_name, arg_name, value_key, _, unit = _METRIC_SPECS[fields["metric"]]

    from . import tools  # lazy: avoids cycles, honours monkeypatching

    handler = getattr(tools, handler_name)
    envelope = handler({arg_name: fields["place"], "lang": fields["lang"]})
    raw_value = (envelope.get("data") or {}).get(value_key)
    if raw_value is None or isinstance(raw_value, bool):
        raise ValueError(
            f"{handler_name} returned no numeric {value_key!r} for "
            f"{fields['place']!r}"
        )
    value = float(raw_value)
    triggered = _compare(value, fields["operator"], fields["threshold"])
    labels = list(envelope.get("labels") or [])
    lang = fields["lang"]

    state_en = "TRIGGERED" if triggered else "not triggered"
    summary = pick(
        lang,
        f"{fields['metric']} for {fields['place']} is {value:g} "
        f"({unit}); rule {fields['operator']} {fields['threshold']:g} "
        f"is {state_en}. {envelope.get('summary', '')}".strip(),
        f"{fields['place']}: {fields['metric']} = {value:g}; "
        f"শর্ত {fields['operator']} {fields['threshold']:g} — "
        f"{'পূরণ হয়েছে' if triggered else 'পূরণ হয়নি'}। "
        f"{envelope.get('summary', '')}".strip(),
        f"{fields['place']} te {fields['metric']} ekhon {value:g}; "
        f"rule {fields['operator']} {fields['threshold']:g} "
        f"{'trigger hoyeche' if triggered else 'trigger hoy nai'}. "
        f"{envelope.get('summary', '')}".strip(),
    )

    result = {
        "subscription_id": rule.get("id"),
        "metric": fields["metric"],
        "place": fields["place"],
        "value": value,
        "threshold": fields["threshold"],
        "operator": fields["operator"],
        "triggered": triggered,
        "channel": fields["channel"],
        "target": fields["target"],
        "lang": lang,
        "summary": summary,
        "source": envelope.get("source", ""),
        "source_labels": labels,
        "disclaimer": envelope.get("disclaimer", ""),
        "checked_at": _now_iso(),
    }
    return result


def check_alerts(
    deliver: bool = False,
    db_path: str | os.PathLike | None = None,
    rules: list[dict] | None = None,
) -> dict:
    """Evaluate enabled subscriptions (or inline ``rules``) and report.

    With ``rules=None`` the enabled subscriptions are loaded from SQLite and
    their ``last_checked_at`` (and ``last_triggered_at`` when triggered) are
    updated. Inline ``rules`` are evaluated without touching the database.

    With ``deliver=True`` every triggered alert is passed to
    :func:`deliver_alert`; delivery outcomes are attached to each result as
    ``delivery`` and also collected in ``deliveries``. A rule that fails to
    evaluate (e.g. unknown place) is captured as a result with
    ``triggered=False``, ``value=None`` and an ``error`` message — one bad
    rule never blocks the rest.

    Returns ``{checked, triggered_count, results, deliveries, labels,
    disclaimer}``.
    """
    from_db = rules is None
    if from_db:
        rules = list_subscriptions(db_path, enabled_only=True)

    results: list[dict] = []
    deliveries: list[dict] = []
    for rule in rules:
        try:
            result = evaluate_rule(rule)
        except Exception as exc:  # captured per-rule, never fatal
            result = {
                "subscription_id": rule.get("id") if isinstance(rule, dict) else None,
                "metric": rule.get("metric") if isinstance(rule, dict) else None,
                "place": rule.get("place") if isinstance(rule, dict) else None,
                "value": None,
                "threshold": rule.get("threshold") if isinstance(rule, dict) else None,
                "operator": rule.get("operator", ">=") if isinstance(rule, dict) else ">=",
                "triggered": False,
                "channel": rule.get("channel", "none") if isinstance(rule, dict) else "none",
                "target": rule.get("target", "") if isinstance(rule, dict) else "",
                "lang": rule.get("lang", "en") if isinstance(rule, dict) else "en",
                "summary": f"Could not evaluate alert: {exc}",
                "source": "",
                "source_labels": [],
                "disclaimer": "",
                "checked_at": _now_iso(),
                "error": str(exc),
            }
        if deliver and result["triggered"]:
            delivery = deliver_alert(result)
            result["delivery"] = delivery
            deliveries.append(delivery)
        results.append(result)

    if from_db and results:
        now = _now_iso()
        with _connect(db_path) as conn:
            for result in results:
                if result["subscription_id"] is None:
                    continue
                if result["triggered"]:
                    conn.execute(
                        "UPDATE subscriptions SET last_checked_at = ?, "
                        "last_triggered_at = ? WHERE id = ?",
                        (now, now, result["subscription_id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE subscriptions SET last_checked_at = ? WHERE id = ?",
                        (now, result["subscription_id"]),
                    )

    return {
        "checked": len(results),
        "triggered_count": sum(1 for r in results if r["triggered"]),
        "results": results,
        "deliveries": deliveries,
        "labels": ["estimate"],
        "disclaimer": (
            "Alert values may be estimates/simulations (see each result's "
            "source_labels). This is not an official warning; follow FFWC/BMD "
            "for floods and your distribution company for power outages."
        ),
    }


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------


def post_json(url: str, payload: dict, timeout: float = 8.0) -> int:
    """POST ``payload`` as JSON to ``url``; return the HTTP status code.

    Module-level and mockable: tests monkeypatch ``alerts.post_json`` so no
    test touches the network. Raises on transport/HTTP errors — callers
    (:func:`deliver_alert`) capture them.
    """
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": _USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        response.read()
        return int(response.status)


def build_webhook_payload(alert: dict) -> dict:
    """Build the JSON body POSTed to webhook targets (see docs/ALERTS.md)."""
    return {
        "event": "bd_civic_alert",
        "triggered": bool(alert.get("triggered")),
        "subscription_id": alert.get("subscription_id"),
        "metric": alert.get("metric"),
        "place": alert.get("place"),
        "value": alert.get("value"),
        "threshold": alert.get("threshold"),
        "operator": alert.get("operator"),
        "lang": alert.get("lang", "en"),
        "summary": alert.get("summary", ""),
        "source": alert.get("source", ""),
        "source_labels": list(alert.get("source_labels") or []),
        "disclaimer": alert.get("disclaimer", ""),
        "checked_at": alert.get("checked_at"),
    }


def build_telegram_payload(alert: dict) -> dict:
    """Build a Telegram Bot API ``sendMessage`` payload for ``alert``.

    ``alert["target"]`` is the chat_id. The bot token is *not* part of the
    payload (it lives in the request URL, from the environment only).
    """
    labels = ", ".join(alert.get("source_labels") or []) or "live/modelled"
    lines = [
        "<b>BD Civic alert</b>",
        html.escape(str(alert.get("summary", ""))),
        html.escape(
            f"{alert.get('metric')} for {alert.get('place')}: "
            f"{alert.get('value')} (rule {alert.get('operator')} "
            f"{alert.get('threshold')})"
        ),
        html.escape(f"Source: {alert.get('source', '')} [{labels}]"),
    ]
    if alert.get("disclaimer"):
        lines.append(html.escape(str(alert["disclaimer"])))
    return {
        "chat_id": str(alert.get("target", "")).strip(),
        "text": "\n".join(lines),
        "parse_mode": "HTML",
    }


def deliver_alert(alert: dict) -> dict:
    """Deliver one evaluated alert via its channel; never raises.

    Returns ``{channel, status, ...}`` where status is one of
    ``"delivered"``, ``"failed"`` (with ``error``), ``"skipped"`` (channel
    ``none``) or ``"telegram_payload_ready"`` (no bot token in env; the
    payload is included for inspection/forwarding).
    """
    channel = str(alert.get("channel") or "none").strip().lower()
    target = str(alert.get("target") or "").strip()

    if channel == "none":
        return {"channel": "none", "status": "skipped",
                "detail": "channel 'none': evaluate-only subscription"}

    if channel == "webhook":
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return {"channel": "webhook", "status": "failed",
                    "target": target,
                    "error": "webhook target must be an http(s) URL"}
        payload = build_webhook_payload(alert)
        try:
            status_code = post_json(target, payload)
        except Exception as exc:  # delivery failures are data, not crashes
            return {"channel": "webhook", "status": "failed",
                    "target": target, "error": str(exc), "payload": payload}
        return {"channel": "webhook", "status": "delivered",
                "target": target, "status_code": status_code,
                "payload": payload}

    if channel == "telegram":
        if not target:
            return {"channel": "telegram", "status": "failed",
                    "error": "telegram target (chat_id) is required"}
        payload = build_telegram_payload(alert)
        token = os.environ.get(_ENV_TELEGRAM_TOKEN, "").strip()
        if not token:
            return {
                "channel": "telegram",
                "status": "telegram_payload_ready",
                "detail": (
                    f"{_ENV_TELEGRAM_TOKEN} is not set; payload built but "
                    "not sent. Set the env var to enable sending."
                ),
                "payload": payload,
            }
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            status_code = post_json(url, payload)
        except Exception as exc:
            # Never echo the URL: it contains the bot token.
            return {"channel": "telegram", "status": "failed",
                    "error": _redact_token(str(exc), token),
                    "payload": payload}
        return {"channel": "telegram", "status": "delivered",
                "status_code": status_code, "payload": payload}

    return {"channel": channel, "status": "failed",
            "error": f"unknown channel {channel!r}; expected {', '.join(CHANNELS)}"}


def _redact_token(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text
