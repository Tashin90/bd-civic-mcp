# Alerts — threshold subscriptions, webhook & Telegram delivery

BD Civic MCP can watch civic metrics and notify you when a threshold is
crossed — for example *"flood risk in Sunamganj ≥ 70"* or *"Dhaka AQI ≥ 200"*.
Subscriptions are stored locally in SQLite; checking is pull-based (you, a
cron job, or an MCP/API call runs the check), so there is no always-on
daemon and no account anywhere.

> **Honesty labels — read this first.** Several metrics are
> **estimates/simulations**, not official measurements: `flood_risk`,
> `load_shedding_risk` and `traffic_congestion` are models, and
> `aqi`/`temperature_c` fall back to seasonal estimates when the live API is
> unreachable. Every evaluation and delivery payload carries
> `source_labels` (e.g. `["estimate", "simulated"]`,
> `["estimate", "offline-fallback"]`) and the handler's `disclaimer`.
> **An alert is not an official warning.** For floods follow
> [FFWC](https://www.ffwc.gov.bd) / [BMD](https://www.bmd.gov.bd); for power
> outages follow your distribution company (DPDC/DESCO/NESCO/WZPDCL/PBS)
> and PDB notices; for emergencies call **999**.

## Metrics

| Metric | Place means | Value | Threshold range |
| --- | --- | --- | --- |
| `flood_risk` | district (e.g. `Sunamganj`) | risk score 0–100 (estimate) | 0–100 |
| `load_shedding_risk` | city (e.g. `Dhaka`) | risk score 0–100 (estimate) | 0–100 |
| `aqi` | city | US AQI | 0–1000 |
| `temperature_c` | city | temperature in °C | −20–60 |
| `traffic_congestion` | Dhaka area (e.g. `Farmgate`) | congestion index 0–1 (simulated) | 0–1 |

Operators: `>=` (default), `>`, `<=`, `<`, `==`, `!=`.
Channels: `webhook`, `telegram`, `none` (evaluate only).
Languages: `en`, `bn`, `banglish` — summaries follow the subscription `lang`.

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `BD_CIVIC_ALERTS_DB` | SQLite file for subscriptions | `~/.bd-civic-mcp/alerts.db` |
| `BD_CIVIC_TELEGRAM_BOT_TOKEN` | Telegram bot token (enables sending) | unset → payload-only mode |
| `BD_CIVIC_OFFLINE` | `1` forces offline estimate fallbacks in handlers | unset |

The Telegram token is read **only** from the environment. It is never
hardcoded, stored in the database, logged, or included in any returned
payload. Never commit it to git.

## MCP tools (integration surface)

| Tool | Arguments | Returns |
| --- | --- | --- |
| `subscribe_alert` | `metric`, `place`, `threshold`, optional `operator`, `channel`, `target`, `lang` | the created subscription (with `id`) |
| `list_alert_subscriptions` | — | all subscriptions incl. `enabled`, `last_checked_at`, `last_triggered_at` |
| `check_alerts` | optional `deliver` (bool), optional inline `rules` list | `{checked, triggered_count, results[], deliveries[], labels, disclaimer}` |

Example tool arguments:

```json
{"metric": "flood_risk", "place": "Sunamganj", "threshold": 70,
 "operator": ">=", "channel": "telegram", "target": "123456789",
 "lang": "banglish"}
```

`check_alerts` with inline rules (no subscription needed, database untouched):

```json
{"deliver": false,
 "rules": [{"metric": "aqi", "place": "Dhaka", "threshold": 200}]}
```

Each entry in `results` looks like:

```json
{
  "subscription_id": 1,
  "metric": "flood_risk", "place": "Sunamganj",
  "value": 74.0, "threshold": 70.0, "operator": ">=",
  "triggered": true,
  "channel": "telegram", "target": "123456789", "lang": "banglish",
  "summary": "Sunamganj te flood_risk ekhon 74; rule >= 70 trigger hoyeche. ...",
  "source": "Open-Meteo rainfall forecast + BD Civic proneness dataset",
  "source_labels": ["estimate"],
  "disclaimer": "ESTIMATE ONLY: ... NOT an official flood warning ...",
  "checked_at": "2027-07-01T06:00:00+00:00"
}
```

A rule that cannot be evaluated (unknown place, …) does not fail the whole
check: its result has `triggered: false`, `value: null` and an `error`
message.

## CLI

```bash
# Add subscriptions
bd-civic alerts add --metric flood_risk --place Sunamganj --threshold 70 \
    --channel telegram --target 123456789 --lang banglish
bd-civic alerts add --metric aqi --place Dhaka --threshold 200 \
    --channel webhook --target https://example.com/hooks/bd-civic
bd-civic alerts add --metric traffic_congestion --place Farmgate \
    --threshold 0.8 --channel none

# List them (id, metric, place, rule, channel, enabled, last triggered)
bd-civic alerts list

# Evaluate all enabled subscriptions; --deliver also sends notifications
bd-civic alerts check
bd-civic alerts check --deliver
```

Run it on a schedule with cron, e.g. every 30 minutes in monsoon:

```cron
*/30 * * * *  BD_CIVIC_TELEGRAM_BOT_TOKEN=... bd-civic alerts check --deliver
```

## HTTP API

| Route | Purpose |
| --- | --- |
| `POST /api/alerts/subscriptions` | create (JSON body = subscribe arguments) |
| `GET /api/alerts/subscriptions` | list subscriptions |
| `DELETE /api/alerts/subscriptions/{id}` | delete one |
| `POST /api/alerts/subscriptions/{id}/enabled` | enable/disable (`{"enabled": false}`) |
| `POST /api/alerts/check` | evaluate; body `{"deliver": true}` or inline `{"rules": [...]}` |

> **Security note for API deployments:** webhook targets are user-supplied
> URLs that the server POSTs to (SSRF surface). On a public deployment,
> restrict who can create subscriptions, or allow-list webhook hosts, and
> keep the Telegram token in the server environment only.

## Webhook delivery

When a rule triggers and `deliver` is on, the server POSTs JSON to the
subscription's `target` URL:

```json
{
  "event": "bd_civic_alert",
  "triggered": true,
  "subscription_id": 1,
  "metric": "aqi", "place": "Dhaka",
  "value": 245.0, "threshold": 200.0, "operator": ">=",
  "lang": "en",
  "summary": "aqi for Dhaka is 245 (US AQI); rule >= 200 is TRIGGERED. ...",
  "source": "Open-Meteo air-quality API (CAMS model data)",
  "source_labels": [],
  "disclaimer": "Modelled air-quality data, not a ground station reading.",
  "checked_at": "2027-01-02T07:22:50+00:00"
}
```

Delivery outcomes are reported, never raised:
`{"channel": "webhook", "status": "delivered", "status_code": 200, ...}` or
`{"channel": "webhook", "status": "failed", "error": "...", ...}`.

## Telegram delivery

1. Talk to [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token.
2. Message your bot once, then get your chat id (e.g. via
   `https://api.telegram.org/bot<TOKEN>/getUpdates`, or a chat-id helper bot).
   For a group, add the bot to the group and use the group's (negative) id.
3. Export the token — **environment only, never in code or git**:

   ```bash
   export BD_CIVIC_TELEGRAM_BOT_TOKEN="123456:ABC-..."   # your token here
   ```
4. Subscribe with `--channel telegram --target <chat_id>` (or the MCP/API
   equivalents) and run `bd-civic alerts check --deliver`.

If the token env var is **not** set, nothing is sent; delivery returns
`status: "telegram_payload_ready"` together with the exact Bot API payload
that would be sent, so you can inspect or forward it yourself:

```json
{
  "channel": "telegram",
  "status": "telegram_payload_ready",
  "payload": {
    "chat_id": "123456789",
    "text": "<b>BD Civic alert</b>\n...summary...\nSource: ... [estimate]\nESTIMATE ONLY: ...",
    "parse_mode": "HTML"
  }
}
```

## Python API

```python
from bd_civic_mcp import alerts

sub = alerts.create_subscription(
    "flood_risk", "Sunamganj", 70,
    channel="telegram", target="123456789", lang="banglish",
)                                   # db_path=... overrides the DB file
alerts.list_subscriptions()         # enabled_only=True to filter
alerts.set_enabled(sub["id"], False)
alerts.delete_subscription(sub["id"])

one = alerts.evaluate_rule({"metric": "aqi", "place": "Dhaka", "threshold": 200})
report = alerts.check_alerts(deliver=True)                 # from SQLite
report = alerts.check_alerts(rules=[{...}, {...}])         # inline, no DB
outcome = alerts.deliver_alert(one)  # captured failure, never raises
```

Invalid input (unknown metric/operator/channel/lang, out-of-range
threshold, webhook target that is not an http(s) URL, telegram without a
chat_id) raises `ValueError` with a message naming the valid options.
