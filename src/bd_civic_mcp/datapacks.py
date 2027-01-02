"""Community data packs for BD Civic MCP: local JSON/YAML datasets.

A *data pack* is a single ``.json``, ``.yaml`` or ``.yml`` file that adds or
overrides local knowledge — districts, bus routes, market prices, emergency
numbers — and may declare simple *custom tools* (static summary + data).
Packs are loaded from a directory given explicitly or via the
``BD_CIVIC_DATA_PACKS`` environment variable. See ``docs/DATA_PACKS.md``.

Pack schema (all sections optional except ``name``/``version``)::

    {
      "name": "my-area-pack",            # required, non-empty string
      "version": "1.0.0",                # required
      "description": "...",              # optional
      "districts": [{"name", "division", "population_approx",
                     "area_km2_approx", "known_for"}],
      "bus_routes": [{"route", "from", "to", "via": [..]}],
      "market_prices": [{"item", "unit", "typical_bdt", "price_bdt_min",
                         "price_bdt_max", "aliases": [..]}],
      "emergency_numbers": [{"name", "number", "categories": [..]}],
      "custom_tools": [{"name", "description", "summary", "data": {..}}]
    }

Custom tool names must match ``^[a-z][a-z0-9_]{2,63}$`` and must not collide
with ``reserved_names`` (the built-in tool names, passed in by the caller)
or with a custom tool from an earlier pack.

Honesty note: pack data is *community/curated* data, not an official feed.
Every merged entry is tagged with its source ``pack`` name so consumers can
label it (e.g. ``labels=["curated", "data-pack"]``) and users can verify it
locally. Prices/routes/hotlines in packs are samples unless the pack author
states otherwise.

YAML support is zero-dependency: PyYAML is used when installed, otherwise a
small built-in subset parser (:func:`parse_yaml_subset`) handles the pack
structure — nested maps/lists, ``- key: value`` list items, flow lists/maps,
quoted strings, numbers, booleans, nulls, comments and ``|``/``>`` block
scalars. Anchors, tags and multi-document files raise a clear error asking
for PyYAML or JSON instead.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

__all__ = [
    "CUSTOM_TOOL_NAME_RE",
    "SECTIONS",
    "validate_pack",
    "load_packs",
    "list_packs",
    "parse_yaml_subset",
    "YamlSubsetError",
]

CUSTOM_TOOL_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
SECTIONS = (
    "districts",
    "bus_routes",
    "market_prices",
    "emergency_numbers",
    "custom_tools",
)
_TOP_LEVEL_KEYS = {"name", "version", "description", *SECTIONS}
_ENV_DIR = "BD_CIVIC_DATA_PACKS"
_PACK_SUFFIXES = (".json", ".yaml", ".yml")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require_str(errors: list[str], where: str, entry: dict, field: str) -> None:
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{where}: '{field}' is required and must be a non-empty string")


def _require_str_list(errors: list[str], where: str, entry: dict, field: str) -> None:
    value = entry.get(field)
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        errors.append(f"{where}: '{field}' must be a list of non-empty strings")


def _validate_district(errors: list[str], where: str, entry: dict) -> None:
    _require_str(errors, where, entry, "name")
    _require_str(errors, where, entry, "division")
    _require_str(errors, where, entry, "known_for")
    for field in ("population_approx", "area_km2_approx"):
        value = entry.get(field)
        if not _is_number(value) or value <= 0:
            errors.append(f"{where}: '{field}' must be a positive number")


def _validate_bus_route(errors: list[str], where: str, entry: dict) -> None:
    for field in ("route", "from", "to"):
        _require_str(errors, where, entry, field)
    _require_str_list(errors, where, entry, "via")


def _validate_market_price(errors: list[str], where: str, entry: dict) -> None:
    _require_str(errors, where, entry, "item")
    _require_str(errors, where, entry, "unit")
    _require_str_list(errors, where, entry, "aliases")
    numbers = {}
    for field in ("typical_bdt", "price_bdt_min", "price_bdt_max"):
        value = entry.get(field)
        if not _is_number(value) or value < 0:
            errors.append(f"{where}: '{field}' must be a non-negative number")
        else:
            numbers[field] = value
    if len(numbers) == 3:
        if numbers["price_bdt_min"] > numbers["price_bdt_max"]:
            errors.append(f"{where}: price_bdt_min must be <= price_bdt_max")
        elif not (
            numbers["price_bdt_min"]
            <= numbers["typical_bdt"]
            <= numbers["price_bdt_max"]
        ):
            errors.append(
                f"{where}: typical_bdt must be between price_bdt_min and "
                "price_bdt_max"
            )


def _validate_emergency_number(errors: list[str], where: str, entry: dict) -> None:
    _require_str(errors, where, entry, "name")
    number = entry.get("number")
    # Accept an unquoted YAML/JSON integer (e.g. 999); it is coerced to str
    # when packs are merged. Anything else must be a non-empty string so
    # numbers like "09638-..." keep their formatting.
    if isinstance(number, bool) or not (
        (isinstance(number, str) and number.strip()) or isinstance(number, int)
    ):
        errors.append(f"{where}: 'number' is required (string, e.g. \"999\")")
    _require_str_list(errors, where, entry, "categories")


def _validate_custom_tool(
    errors: list[str],
    where: str,
    entry: dict,
    reserved_names: set[str],
    seen_names: set[str],
) -> None:
    name = entry.get("name")
    if not isinstance(name, str) or not CUSTOM_TOOL_NAME_RE.match(name):
        errors.append(
            f"{where}: custom tool 'name' must match "
            f"^[a-z][a-z0-9_]{{2,63}}$; got {name!r}"
        )
    else:
        if name in reserved_names:
            errors.append(
                f"{where}: custom tool name {name!r} collides with a "
                "reserved/built-in tool name"
            )
        if name in seen_names:
            errors.append(f"{where}: duplicate custom tool name {name!r} in pack")
        seen_names.add(name)
    _require_str(errors, where, entry, "description")
    _require_str(errors, where, entry, "summary")
    if not isinstance(entry.get("data"), dict):
        errors.append(f"{where}: 'data' is required and must be an object/dict")


_SECTION_VALIDATORS = {
    "districts": _validate_district,
    "bus_routes": _validate_bus_route,
    "market_prices": _validate_market_price,
    "emergency_numbers": _validate_emergency_number,
    # custom_tools handled separately (needs reserved/seen names)
}


def validate_pack(
    pack: Any, reserved_names: Any = None
) -> list[str]:
    """Validate one parsed pack; return a list of error strings ([] = valid).

    ``reserved_names`` is an optional iterable of tool names custom tools
    must not reuse (pass the built-in registry keys when integrating).
    """
    errors: list[str] = []
    reserved = {str(name) for name in (reserved_names or ())}
    if not isinstance(pack, dict):
        return [f"pack must be an object/dict; got {type(pack).__name__}"]

    unknown = sorted(set(pack) - _TOP_LEVEL_KEYS)
    if unknown:
        errors.append(
            f"unknown top-level key(s): {', '.join(unknown)} "
            f"(allowed: {', '.join(sorted(_TOP_LEVEL_KEYS))})"
        )

    _require_str(errors, "pack", pack, "name")
    version = pack.get("version")
    if isinstance(version, bool) or not (
        (isinstance(version, str) and version.strip()) or _is_number(version)
    ):
        errors.append("pack: 'version' is required (string, e.g. \"1.0.0\")")
    if "description" in pack and not isinstance(pack["description"], str):
        errors.append("pack: 'description' must be a string")

    seen_tool_names: set[str] = set()
    for section in SECTIONS:
        if section not in pack:
            continue
        entries = pack[section]
        if not isinstance(entries, list):
            errors.append(f"pack: '{section}' must be a list")
            continue
        for index, entry in enumerate(entries):
            where = f"{section}[{index}]"
            if not isinstance(entry, dict):
                errors.append(f"{where}: entry must be an object/dict")
                continue
            if section == "custom_tools":
                _validate_custom_tool(
                    errors, where, entry, reserved, seen_tool_names
                )
            else:
                _SECTION_VALIDATORS[section](errors, where, entry)
    return errors


# ---------------------------------------------------------------------------
# Loading / merging
# ---------------------------------------------------------------------------


def _resolve_dir(dir: str | os.PathLike | None) -> Path | None:
    if dir is not None:
        return Path(dir).expanduser()
    env = os.environ.get(_ENV_DIR, "").strip()
    return Path(env).expanduser() if env else None


def _empty_result() -> dict:
    result: dict[str, Any] = {"packs": [], "errors": []}
    for section in SECTIONS:
        result[section] = []
    return result


def _normalize_entry(section: str, entry: dict, pack_name: str) -> dict:
    merged = dict(entry)
    if section == "emergency_numbers":
        merged["number"] = str(merged["number"])
    merged["pack"] = pack_name
    return merged


def load_packs(
    dir: str | os.PathLike | None = None,
    reserved_names: Any = None,
) -> dict:
    """Load and merge every pack in ``dir`` (or ``$BD_CIVIC_DATA_PACKS``).

    Returns ``{packs, errors, districts, bus_routes, market_prices,
    emergency_numbers, custom_tools}``. ``packs`` holds one metadata dict
    per successfully loaded pack (name, version, description, file, path,
    per-section counts). Merged entries are tagged with ``pack`` (the pack
    name). Invalid files/packs never raise: they are reported in ``errors``
    as ``{"file": ..., "errors": [...]}`` and skipped (a duplicate custom
    tool across packs is reported and the later tool dropped, keeping the
    rest of that pack). With no directory configured, or a missing
    directory, an empty result is returned (missing dir adds one error).
    """
    result = _empty_result()
    directory = _resolve_dir(dir)
    if directory is None:
        return result
    if not directory.is_dir():
        result["errors"].append(
            {"file": str(directory),
             "errors": [f"data pack directory does not exist: {directory}"]}
        )
        return result

    reserved = {str(name) for name in (reserved_names or ())}
    seen_tool_names: set[str] = set()
    files = sorted(
        path for path in directory.iterdir()
        if path.is_file()
        and path.suffix.lower() in _PACK_SUFFIXES
        and not path.name.startswith(".")
    )
    for path in files:
        try:
            pack = _load_pack_file(path)
        except Exception as exc:  # parse errors are data, not crashes
            result["errors"].append({"file": path.name, "errors": [str(exc)]})
            continue
        errors = validate_pack(pack, reserved_names=reserved)
        if errors:
            result["errors"].append({"file": path.name, "errors": errors})
            continue

        pack_name = str(pack["name"]).strip()
        counts = {}
        for section in SECTIONS:
            entries = pack.get(section) or []
            kept = 0
            for entry in entries:
                if section == "custom_tools":
                    tool_name = entry["name"]
                    if tool_name in seen_tool_names:
                        result["errors"].append({
                            "file": path.name,
                            "errors": [
                                f"custom tool {tool_name!r} already provided "
                                "by an earlier pack; skipping duplicate"
                            ],
                        })
                        continue
                    seen_tool_names.add(tool_name)
                result[section].append(_normalize_entry(section, entry, pack_name))
                kept += 1
            counts[section] = kept
        result["packs"].append({
            "name": pack_name,
            "version": str(pack["version"]),
            "description": pack.get("description", ""),
            "file": path.name,
            "path": str(path),
            "counts": counts,
        })
    return result


def list_packs(
    dir: str | os.PathLike | None = None,
    reserved_names: Any = None,
) -> list[dict]:
    """Return metadata for each valid pack in ``dir`` (see :func:`load_packs`)."""
    return load_packs(dir, reserved_names=reserved_names)["packs"]


def _load_pack_file(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {path.name}: {exc}") from exc
    return _load_yaml(text)


def _load_yaml(text: str) -> Any:
    try:
        import yaml  # PyYAML, when the user has installed it
    except ImportError:
        return parse_yaml_subset(text)
    try:
        return yaml.safe_load(text)
    except Exception as exc:
        raise ValueError(f"invalid YAML: {exc}") from exc


# ---------------------------------------------------------------------------
# YAML subset parser (zero-dependency fallback)
# ---------------------------------------------------------------------------


class YamlSubsetError(ValueError):
    """Raised when YAML uses a feature outside the built-in subset."""


def _strip_comment(text: str) -> str:
    """Drop a trailing ``# comment`` that is outside quotes/flow scalars."""
    in_single = in_double = False
    for i, char in enumerate(text):
        if in_single:
            if char == "'":
                in_single = False
        elif in_double:
            if char == '"' and text[i - 1] != "\\":
                in_double = False
        elif char == "'":
            in_single = True
        elif char == '"':
            in_double = True
        elif char == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
    return text


def _tokenize_yaml(text: str) -> list[list[Any]]:
    """Return [indent, content, lineno] rows, skipping blanks/comments/docs."""
    rows: list[list[Any]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise YamlSubsetError(
                f"YAML line {lineno}: tabs are not supported for indentation; "
                "use spaces (or install PyYAML / use JSON)"
            )
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in ("---", "..."):
            if rows:
                raise YamlSubsetError(
                    f"YAML line {lineno}: multi-document YAML is not supported "
                    "by the built-in parser; install PyYAML or use JSON"
                )
            continue
        content = _strip_comment(raw).rstrip()
        if not content.strip():
            continue
        indent = len(content) - len(content.lstrip(" "))
        rows.append([indent, content.strip(), lineno])
    return rows


def _split_key(content: str) -> tuple[str, str] | None:
    """Split ``key: value`` / ``key:`` respecting quotes; None if not a pair."""
    in_single = in_double = False
    depth = 0
    for i, char in enumerate(content):
        if in_single:
            if char == "'":
                in_single = False
        elif in_double:
            if char == '"' and content[i - 1] != "\\":
                in_double = False
        elif char == "'":
            in_single = True
        elif char == '"':
            in_double = True
        elif char in "[{":
            depth += 1
        elif char in "]}":
            depth -= 1
        elif char == ":" and depth == 0:
            rest = content[i + 1:]
            if rest == "" or rest.startswith(" "):
                key = content[:i].strip()
                if not key:
                    return None
                return _parse_scalar(key), rest.strip()
    return None


def _split_flow(inner: str, lineno: int) -> list[str]:
    parts, current = [], []
    in_single = in_double = False
    depth = 0
    for i, char in enumerate(inner):
        if in_single:
            current.append(char)
            if char == "'":
                in_single = False
        elif in_double:
            current.append(char)
            if char == '"' and inner[i - 1] != "\\":
                in_double = False
        elif char == "'":
            in_single = True
            current.append(char)
        elif char == '"':
            in_double = True
            current.append(char)
        elif char in "[{":
            depth += 1
            current.append(char)
        elif char in "]}":
            depth -= 1
            current.append(char)
        elif char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    tail = "".join(current).strip()
    if tail or parts:
        parts.append(tail)
    if in_single or in_double or depth != 0:
        raise YamlSubsetError(f"YAML line {lineno}: unbalanced flow value")
    return parts


def _parse_scalar(text: str, lineno: int = 0) -> Any:
    text = text.strip()
    if text.startswith(("&", "*", "!", "|", ">")) and text not in ("|", ">"):
        raise YamlSubsetError(
            f"YAML line {lineno}: anchors/aliases/tags are not supported by "
            "the built-in parser; install PyYAML or use JSON"
        )
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part, lineno) for part in _split_flow(inner, lineno)]
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        result = {}
        if inner:
            for part in _split_flow(inner, lineno):
                pair = _split_key(part)
                if pair is None:
                    raise YamlSubsetError(
                        f"YAML line {lineno}: bad flow mapping entry {part!r}"
                    )
                result[pair[0]] = _parse_scalar(pair[1], lineno) if pair[1] else None
        return result
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1].replace("''", "'")
    lowered = text.lower()
    if lowered in ("null", "~", "none"):
        return None
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


class _YamlParser:
    def __init__(self, rows: list[list[Any]]):
        self.rows = rows
        self.pos = 0

    def parse(self) -> Any:
        if not self.rows:
            return None
        value = self._parse_node(self.rows[0][0])
        if self.pos < len(self.rows):
            indent, content, lineno = self.rows[self.pos]
            raise YamlSubsetError(
                f"YAML line {lineno}: unexpected indentation/content "
                f"{content!r}; check the pack structure (or install PyYAML)"
            )
        return value

    def _peek(self) -> list[Any] | None:
        return self.rows[self.pos] if self.pos < len(self.rows) else None

    @staticmethod
    def _is_list_item(content: str) -> bool:
        return content == "-" or content.startswith("- ")

    def _parse_node(self, min_indent: int) -> Any:
        row = self._peek()
        if row is None or row[0] < min_indent:
            return None
        indent, content, lineno = row
        if self._is_list_item(content):
            return self._parse_list(indent)
        if _split_key(content) is not None:
            return self._parse_map(indent)
        self.pos += 1
        return _parse_scalar(content, lineno)

    def _parse_map(self, indent: int) -> dict:
        result: dict[str, Any] = {}
        while True:
            row = self._peek()
            if row is None or row[0] != indent or self._is_list_item(row[1]):
                break
            pair = _split_key(row[1])
            if pair is None:
                break
            key, value_text = pair
            lineno = row[2]
            if key in result:
                raise YamlSubsetError(f"YAML line {lineno}: duplicate key {key!r}")
            self.pos += 1
            if value_text in ("|", ">", "|-", ">-", "|+", ">+"):
                result[key] = self._parse_block_scalar(indent, folded=value_text[0] == ">")
            elif value_text:
                result[key] = _parse_scalar(value_text, lineno)
            else:
                result[key] = self._parse_nested_value(indent)
        return result

    def _parse_nested_value(self, key_indent: int) -> Any:
        row = self._peek()
        if row is None:
            return None
        indent, content, _ = row
        # A sequence may sit at the same indent as its parent key.
        if self._is_list_item(content) and indent >= key_indent:
            return self._parse_list(indent)
        if indent > key_indent:
            return self._parse_node(indent)
        return None

    def _parse_block_scalar(self, key_indent: int, *, folded: bool) -> str:
        lines = []
        while True:
            row = self._peek()
            if row is None or row[0] <= key_indent:
                break
            lines.append(row[1])
            self.pos += 1
        return (" " if folded else "\n").join(lines)

    def _parse_list(self, indent: int) -> list:
        result = []
        while True:
            row = self._peek()
            if row is None or row[0] != indent or not self._is_list_item(row[1]):
                break
            content, lineno = row[1], row[2]
            rest = content[1:].lstrip(" ")
            if not rest:
                self.pos += 1
                result.append(self._parse_nested_value(indent))
            elif _split_key(rest) is not None:
                # "- key: value": rewrite as a map whose keys align at the
                # column of `rest`, then parse that map (following keys and
                # nested values line up under it in normal YAML style).
                item_indent = indent + (len(content) - len(rest))
                self.rows[self.pos] = [item_indent, rest, lineno]
                result.append(self._parse_map(item_indent))
            else:
                self.pos += 1
                result.append(_parse_scalar(rest, lineno))
        return result


def parse_yaml_subset(text: str) -> Any:
    """Parse the YAML subset used by data packs (see module docstring).

    Raises :class:`YamlSubsetError` (a ``ValueError``) with a line number
    for anything outside the subset.
    """
    return _YamlParser(_tokenize_yaml(text)).parse()
