from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from app.config import get_settings
from app.models import UploadedAsset


class LLMClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.ai_model
        self.enabled = bool(settings.openai_api_key)
        self._client = None
        if self.enabled:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=settings.openai_api_key)
            except Exception:
                self.enabled = False

    async def structured_json(
        self,
        *,
        name: str,
        system: str,
        prompt: str,
        schema: dict[str, Any],
        assets: list[UploadedAsset] | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled or self._client is None:
            return None

        content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
        for asset in assets or []:
            data_url = asset.metadata.get("data_url")
            if isinstance(data_url, str) and data_url.startswith("data:image/"):
                content.append({"type": "input_image", "image_url": data_url})

        try:
            response = await asyncio.to_thread(
                self._client.responses.create,
                model=self.model,
                instructions=system,
                input=[{"role": "user", "content": content}],
                text={
                    "format": {
                        "type": "json_schema",
                        "name": name,
                        "schema": schema,
                        "strict": False,
                    }
                },
            )
        except Exception:
            return None

        raw = getattr(response, "output_text", "") or ""
        if not raw:
            raw = _collect_response_text(response)
        return _parse_json(raw)


def _collect_response_text(response: Any) -> str:
    chunks: list[str] = []
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            text = getattr(content, "text", None)
            if text:
                chunks.append(text)
    return "\n".join(chunks)


def _parse_json(raw: str) -> dict[str, Any] | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except json.JSONDecodeError:
            return None
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None
