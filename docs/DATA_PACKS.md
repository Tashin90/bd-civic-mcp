# Data packs — community JSON/YAML datasets & custom tools

A **data pack** is one `.json`, `.yaml` or `.yml` file that contributes local
knowledge to BD Civic MCP: districts, bus routes, market prices, emergency
numbers, and simple *custom tools* (a static summary + data payload). Packs
let a neighbourhood, campus, union or district maintain its own data without
forking the code — drop files in a directory and point BD Civic MCP at it.

> **Honesty labels.** Pack data is **community/curated data, not an official
> feed**. Prices, routes and hotlines in a pack are samples unless the pack
> author says otherwise, and they go stale. Every merged entry is tagged
> with its source `pack` name so answers can be labelled
> (e.g. `labels=["curated", "data-pack"]`) and users know to verify locally
> before travelling, buying, or relying on a number. For emergencies the
> built-in guidance still applies: call **999**.

## Enabling packs

```bash
export BD_CIVIC_DATA_PACKS=/path/to/my-packs   # directory of .json/.yaml/.yml
```

Or in Python, pass the directory explicitly:

```python
from bd_civic_mcp.datapacks import load_packs, list_packs, validate_pack

result = load_packs("/path/to/my-packs", reserved_names=BUILTIN_TOOL_NAMES)
# {"packs": [...], "errors": [...], "districts": [...], "bus_routes": [...],
#  "market_prices": [...], "emergency_numbers": [...], "custom_tools": [...]}
```

With no directory configured, `load_packs()` returns empty collections (the
built-in datasets are used alone). A missing directory is reported in
`errors`, not raised — a typo in the env var must not crash the server.
Invalid files/packs are likewise reported in `errors` as
`{"file": "...", "errors": ["..."]}` and skipped; valid packs still load.
Files load in filename order; hidden files (`.foo.json`) are ignored.

Working examples live in [`examples/data-packs/`](../examples/data-packs/):
`example-pack.json` (Dhaka local route + price + custom tool) and
`example-pack.yaml` (Sylhet district + route + price + hotline + custom
tool). Both load together with zero errors.

## Pack schema

Only `name` and `version` are required; every section is optional. Unknown
top-level keys are rejected (to catch typos like `bus_route`).

```jsonc
{
  "name": "my-area-pack",          // required, non-empty string
  "version": "1.0.0",              // required (string; numbers accepted)
  "description": "What this pack covers, who maintains it, how fresh it is.",

  "districts": [
    {"name": "Sylhet", "division": "Sylhet",
     "population_approx": 3857000, "area_km2_approx": 3490,
     "known_for": "Tea gardens, Surma river"}
  ],

  "bus_routes": [
    {"route": "Local 12", "from": "Mirpur-10", "to": "Farmgate",
     "via": ["Kazipara", "Agargaon"]}
  ],

  "market_prices": [
    {"item": "banana (sagor)", "unit": "dozen",
     "typical_bdt": 90, "price_bdt_min": 70, "price_bdt_max": 120,
     "aliases": ["banana", "kola", "কলা"]}
  ],

  "emergency_numbers": [
    {"name": "National Emergency Service", "number": "999",
     "categories": ["police", "fire", "medical", "emergency"]}
  ],

  "custom_tools": [
    {"name": "local_rickshaw_fare_guide",
     "description": "Shown to the AI client in the tool list.",
     "summary": "Human-readable answer, returned as the tool summary.",
     "data": {"currency": "BDT", "sample_fares": [/* any JSON object */]}}
  ]
}
```

Validation rules (see `validate_pack`, which returns a list of error
strings — empty means valid):

- `districts[]`: `name`, `division`, `known_for` non-empty strings;
  `population_approx`, `area_km2_approx` positive numbers.
- `bus_routes[]`: `route`, `from`, `to` non-empty strings; `via` a list of
  non-empty strings (may be empty for a direct route).
- `market_prices[]`: `item`, `unit` strings; `typical_bdt`,
  `price_bdt_min`, `price_bdt_max` non-negative numbers with
  `min ≤ typical ≤ max`; `aliases` a list of strings (Bangla/Banglish
  aliases help search a lot).
- `emergency_numbers[]`: `name` string; `number` a string (`"999"` — quote
  it in YAML so formatting survives; a bare integer is accepted and coerced
  to string); `categories` a list of strings.
- `custom_tools[]`: see below.

Merged entries keep their fields and gain `"pack": "<pack name>"` for
provenance. Emergency `number` is always a string after merging.

## Custom tools

A custom tool is a static, read-only tool declared by the pack:

- `name` must match `^[a-z][a-z0-9_]{2,63}$` (lowercase snake_case,
  3–64 chars).
- It must **not** collide with a built-in/reserved tool name — pass
  `reserved_names=` (the built-in registry keys) to `validate_pack` /
  `load_packs` — nor with a custom tool from an earlier pack (the later
  duplicate is reported in `errors` and dropped; the rest of its pack
  still loads).
- `description` is what the MCP client shows the model; write it like the
  built-ins ("Sample … (example data-pack tool)").
- `summary` + `data` become the tool result. When the integration serves
  it, the envelope should carry honesty labels such as
  `labels=["curated", "data-pack"]`, `source="Data pack: <pack name>"` and
  a disclaimer that the data is community-maintained and may be stale.
  Say "sample/example" in the summary itself if the data is illustrative,
  as the bundled examples do.

Custom tools have no code execution, no network and no arguments — by
design. If you need live data, that's a built-in tool, not a pack.

## YAML support (zero-dependency)

JSON always works. YAML works too, with **no extra dependency**: if PyYAML
happens to be installed it is used; otherwise a small built-in subset
parser (`bd_civic_mcp.datapacks.parse_yaml_subset`) handles the pack
structure:

- nested maps and lists by indentation, including `- key: value` list items
- flow lists/maps: `aliases: [tea, cha, চা]`, `data: {currency: BDT}`
- quoted strings (`"999"`, `'it''s'`), numbers, `true`/`false`, `null`
- `#` comments and `|` / `>` block scalars (handy for long summaries)

Not supported by the subset parser (clear error with line number; install
PyYAML or use JSON): anchors/aliases (`&a`/`*a`), tags (`!!str`),
multi-document files, tab indentation.

Tip: quote anything that must stay a string — versions (`version: "1.0.0"`,
not `1.0`) and phone/hotline numbers (`number: "999"`).

## Authoring checklist

1. Copy `examples/data-packs/example-pack.json` (or `.yaml`) and rename the
   pack (`name`, `version`, `description` — include who maintains it and
   how fresh the data is).
2. Keep entries honest: sample prices labelled as samples, approximate
   populations as approximations, routes as "verify locally".
3. Validate before sharing:

   ```python
   from bd_civic_mcp.datapacks import load_packs
   result = load_packs("my-packs", reserved_names=[...built-in tool names...])
   assert result["errors"] == [], result["errors"]
   print(result["packs"])   # metadata + per-section counts
   ```
4. Share the file; users drop it into their `BD_CIVIC_DATA_PACKS` directory.
