"""Nebius Token Factory LLM client (OpenAI-compatible)."""

from __future__ import annotations

import json
import logging
from typing import Any, TypeVar

from openai import OpenAI
from pydantic import BaseModel

from config.settings import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class LLMClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.model = settings.nebius_model
        self._client = OpenAI(
            base_url=settings.nebius_base_url,
            api_key=settings.nebius_api_key or "not-set",
        )

    @property
    def is_available(self) -> bool:
        return bool(get_settings().nebius_api_key)

    def complete_json(
        self,
        system: str,
        user: str,
        fallback: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.is_available:
            logger.warning("NEBIUS_API_KEY not set; using fallback response")
            return fallback or {}

        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
            )
            content = response.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception as e:
            logger.error("LLM call failed: %s", e)
            return fallback or {}

    def complete_text(self, system: str, user: str, fallback: str = "") -> str:
        if not self.is_available:
            return fallback
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.3,
            )
            return response.choices[0].message.content or fallback
        except Exception as e:
            logger.error("LLM text call failed: %s", e)
            return fallback
