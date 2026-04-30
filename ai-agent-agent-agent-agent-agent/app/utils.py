from __future__ import annotations

import re
from typing import Iterable


def compact_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def truncate(text: str, limit: int) -> str:
    text = compact_whitespace(text)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip(" ,.;:-") + "…"


def dedupe_keep_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        cleaned = compact_whitespace(str(value))
        key = cleaned.casefold()
        if cleaned and key not in seen:
            output.append(cleaned)
            seen.add(key)
    return output


def contains_term(text: str, term: str) -> bool:
    if not text or not term:
        return False
    pattern = r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def normalize_locale(locale: str) -> str:
    locale = (locale or "en-US").strip()
    aliases = {
        "en": "en-US",
        "zh": "zh-CN",
        "cn": "zh-CN",
        "es": "es-ES",
        "de": "de-DE",
        "fr": "fr-FR",
        "ja": "ja-JP",
    }
    return aliases.get(locale.lower(), locale)


def schema_for(model_class: object) -> dict:
    if hasattr(model_class, "model_json_schema"):
        return model_class.model_json_schema()  # type: ignore[attr-defined]
    return model_class.schema()  # type: ignore[attr-defined]

