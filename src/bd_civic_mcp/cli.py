"""``bd-civic`` command-line interface over the same tool registry.

Examples:
    bd-civic weather Dhaka --lang banglish
    bd-civic traffic Farmgate
    bd-civic route Uttara Motijheel --json
    bd-civic district Sylhet
    bd-civic tools
    bd-civic serve          # run the MCP stdio server
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .i18n import LANGS
from .tools import call_tool, list_tools


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--lang", choices=LANGS, default="en",
                        help="response language: en, bn or banglish (default en)")
    parser.add_argument("--json", action="store_true",
                        help="print the full result envelope as JSON")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bd-civic",
        description="Bangladesh civic/public data from the terminal "
                    "(same tools as the BD Civic MCP server).",
    )
    parser.add_argument("--version", action="version",
                        version=f"bd-civic-mcp {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text)
        _add_common(p)
        return p

    add("weather", "weather for a city").add_argument("city")
    add("air", "air quality for a city").add_argument("city")
    add("load-shedding", "load-shedding risk estimate").add_argument("city")
    add("traffic", "simulated Dhaka traffic for an area").add_argument("area")
    route = add("route", "plan a Dhaka route between two areas")
    route.add_argument("from_area")
    route.add_argument("to_area")
    add("flood", "flood risk estimate for a district").add_argument("district")
    prayer = add("prayer", "prayer times for a city")
    prayer.add_argument("city")
    prayer.add_argument("--date", help="date YYYY-MM-DD (default today)")
    add("exam", "SSC/HSC/JSC/PSC exam guidance").add_argument("exam")
    add("district", "search the 64 districts").add_argument("query", nargs="+")
    emergency = add("emergency", "emergency/government hotline numbers")
    emergency.add_argument("category", nargs="?",
                           help="police/fire/medical/women/child/govt/utility")
    bus = add("bus", "search curated Dhaka bus routes")
    bus.add_argument("--from", dest="from_stop", help="start stop/area")
    bus.add_argument("--to", dest="to_stop", help="destination stop/area")
    bus.add_argument("query", nargs="?", help="keyword (route name or stop)")
    prices = add("prices", "sample essential-commodity prices (BDT)")
    prices.add_argument("item", nargs="?", help="item, e.g. rice (omit for all)")
    plan = add("plan-day", "Smart Agent: composite day plan for a city")
    plan.add_argument("city")
    plan.add_argument("--area", help="Dhaka area for traffic")
    travel = add("travel-safe", "Smart Agent: travel safety verdict")
    travel.add_argument("from_city")
    travel.add_argument("to_city")
    travel.add_argument("--from-area", dest="from_area")
    travel.add_argument("--to-area", dest="to_area")
    farmer = add("farmer", "Smart Agent: farmer advisory for a district")
    farmer.add_argument("district")
    farmer.add_argument("--crop", help="crop name, e.g. rice")
    exam_day = add("exam-day", "Smart Agent: exam-day plan")
    exam_day.add_argument("exam")
    exam_day.add_argument("--city", default="Dhaka")
    exam_day.add_argument("--area", help="Dhaka area for traffic")

    alerts = sub.add_parser("alerts", help="alert subscriptions (local SQLite)")
    alerts_sub = alerts.add_subparsers(dest="alerts_command", required=True)
    alerts_add = alerts_sub.add_parser("add", help="create an alert subscription")
    _add_common(alerts_add)
    alerts_add.add_argument(
        "metric",
        help="flood_risk|load_shedding_risk|aqi|temperature_c|traffic_congestion",
    )
    alerts_add.add_argument("place")
    alerts_add.add_argument("threshold", type=float)
    alerts_add.add_argument("--operator", default=">=")
    alerts_add.add_argument("--channel", default="none",
                            choices=["webhook", "telegram", "none"])
    alerts_add.add_argument("--target", default="",
                            help="webhook URL or Telegram chat ID")
    alerts_list = alerts_sub.add_parser("list", help="list alert subscriptions")
    _add_common(alerts_list)
    alerts_check = alerts_sub.add_parser("check", help="evaluate alerts")
    _add_common(alerts_check)
    alerts_check.add_argument("--deliver", action="store_true",
                              help="deliver triggered alerts")

    packs = sub.add_parser("packs", help="community data packs")
    packs_sub = packs.add_subparsers(dest="packs_command", required=True)
    packs_list = packs_sub.add_parser("list", help="list loaded data packs")
    _add_common(packs_list)
    packs_list.add_argument("--dir", dest="packs_dir",
                            help="data-pack directory (default $BD_CIVIC_DATA_PACKS)")
    packs_validate = packs_sub.add_parser("validate", help="validate data packs")
    _add_common(packs_validate)
    packs_validate.add_argument("--dir", dest="packs_dir",
                                help="data-pack directory (default $BD_CIVIC_DATA_PACKS)")

    add("tools", "list available MCP tools")
    sub.add_parser("serve", help="run the MCP stdio server")
    return parser


def _tool_call_for(args: argparse.Namespace) -> tuple[str, dict] | None:
    """Map parsed CLI args to (tool name, arguments); None for tools/serve."""
    lang = args.lang
    builders = {
        "weather": lambda: ("get_weather", {"city": args.city, "lang": lang}),
        "air": lambda: ("get_air_quality", {"city": args.city, "lang": lang}),
        "load-shedding": lambda: (
            "get_load_shedding_risk", {"city": args.city, "lang": lang}),
        "traffic": lambda: ("get_traffic", {"area": args.area, "lang": lang}),
        "route": lambda: ("plan_route_dhaka",
                          {"from_area": args.from_area, "to_area": args.to_area,
                           "lang": lang}),
        "flood": lambda: ("get_flood_risk",
                          {"district": args.district, "lang": lang}),
        "prayer": lambda: ("get_prayer_times",
                           {"city": args.city, "date": args.date, "lang": lang}),
        "exam": lambda: ("get_exam_info", {"exam": args.exam, "lang": lang}),
        "district": lambda: ("search_district",
                             {"query": " ".join(args.query), "lang": lang}),
        "emergency": lambda: ("get_emergency_numbers",
                              {"category": args.category, "lang": lang}),
        "bus": lambda: ("get_bus_routes_dhaka",
                        {"from": args.from_stop, "to": args.to_stop,
                         "query": args.query, "lang": lang}),
        "prices": lambda: ("get_market_prices",
                           {"item": args.item, "lang": lang}),
        "plan-day": lambda: ("plan_my_day",
                             {"city": args.city, "area": args.area, "lang": lang}),
        "travel-safe": lambda: ("is_safe_to_travel",
                                {"from_city": args.from_city,
                                 "to_city": args.to_city,
                                 "from_area": args.from_area,
                                 "to_area": args.to_area, "lang": lang}),
        "farmer": lambda: ("farmer_advisory",
                           {"district": args.district, "crop": args.crop,
                            "lang": lang}),
        "exam-day": lambda: ("exam_day_assistant",
                             {"exam": args.exam, "city": args.city,
                              "area": args.area, "lang": lang}),
    }
    builder = builders.get(args.command)
    return builder() if builder else None


def _print_human(result: dict) -> None:
    print(result["summary"])
    if result.get("labels"):
        print(f"[{', '.join(result['labels'])}] source: {result['source']}")
    else:
        print(f"source: {result['source']}")
    print(json.dumps(result["data"], ensure_ascii=False, indent=2))
    if result.get("disclaimer"):
        print(f"Note: {result['disclaimer']}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        from .server import main as serve_main

        return serve_main()
    if args.command == "tools":
        tools = list_tools()
        if args.json:
            print(json.dumps(tools, ensure_ascii=False, indent=2))
        else:
            for tool in tools:
                print(f"{tool['name']}: {tool['description']}")
        return 0

    if args.command == "alerts":
        from .alerts import check_alerts, create_subscription, list_subscriptions

        try:
            if args.alerts_command == "add":
                result = {"subscription": create_subscription(
                    metric=args.metric, place=args.place,
                    threshold=args.threshold, operator=args.operator,
                    channel=args.channel, target=args.target, lang=args.lang)}
            elif args.alerts_command == "list":
                subs = list_subscriptions()
                result = {"count": len(subs), "subscriptions": subs}
            else:
                result = check_alerts(deliver=args.deliver)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if args.command == "packs":
        from .datapacks import list_packs, load_packs

        if args.packs_command == "list":
            packs = list_packs(args.packs_dir)
            result = {"count": len(packs), "packs": packs}
        else:
            loaded = load_packs(args.packs_dir)
            result = {
                "packs": [p.get("name") for p in loaded.get("packs", [])],
                "errors": loaded.get("errors", []),
                "valid": not loaded.get("errors"),
            }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("valid", True) else 2

    call = _tool_call_for(args)
    assert call is not None  # all remaining commands map to a tool
    name, arguments = call
    # Drop None optionals so tool defaults apply cleanly.
    arguments = {k: v for k, v in arguments.items() if v is not None}
    try:
        result = call_tool(name, arguments)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_human(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
