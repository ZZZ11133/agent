from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.config import get_settings
from app.models import TargetPlatform


@lru_cache
def load_policies() -> dict[str, dict[str, Any]]:
    with get_settings().policy_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def get_policy(platform: TargetPlatform) -> dict[str, Any]:
    policies = load_policies()
    return policies.get(platform.value, policies[TargetPlatform.amazon_us.value])


def list_platforms() -> list[dict[str, str]]:
    return [
        {"id": key, "name": value.get("display_name", key)}
        for key, value in load_policies().items()
    ]

