"""Minimal trilingual summary helpers: English, Bangla script, Banglish."""

from __future__ import annotations

LANGS = ("en", "bn", "banglish")
DEFAULT_LANG = "en"


def normalize_lang(value: object) -> str:
    """Validate/normalize a ``lang`` argument; raise ValueError if invalid."""
    if value is None:
        return DEFAULT_LANG
    lang = str(value).strip().lower()
    aliases = {"english": "en", "bangla": "bn", "bengali": "bn", "bn-bd": "bn"}
    lang = aliases.get(lang, lang)
    if lang not in LANGS:
        raise ValueError(f"lang must be one of {', '.join(LANGS)}; got {value!r}")
    return lang


def pick(lang: str, en: str, bn: str, banglish: str) -> str:
    """Return the summary string for ``lang``."""
    return {"en": en, "bn": bn, "banglish": banglish}.get(lang, en)
