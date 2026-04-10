"""OpenAI-compatible LLM client for task2 assistant."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://llmapi.paratera.com/v1"
DEFAULT_MODEL = "GLM-4-Flash"
DEFAULT_API_KEY = ""


@dataclass
class LLMConfig:
    base_url: str = DEFAULT_BASE_URL
    api_key: str = DEFAULT_API_KEY
    model: str = DEFAULT_MODEL
    temperature: float = 0.1
    max_tokens: int = 4096
    timeout: float = 30.0

    @classmethod
    def from_env(cls) -> "LLMConfig":
        return cls(
            base_url=os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL),
            api_key=os.getenv("LLM_API_KEY", DEFAULT_API_KEY),
            model=os.getenv("LLM_MODEL", DEFAULT_MODEL),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.1")),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "1024")),
            timeout=float(os.getenv("LLM_TIMEOUT", "30")),
        )


class LLMClient:
    """Lightweight OpenAI-compatible chat completion client with connection pooling."""

    def __init__(self, config: LLMConfig | None = None) -> None:
        self.config = config or LLMConfig.from_env()
        if not self.config.api_key:
            logger.warning("LLM_API_KEY not set, LLM features disabled")
        # Use connection pool: reuse TCP+SSL across calls, avoid repeated handshakes
        self._client = httpx.Client(
            timeout=httpx.Timeout(
                connect=15.0,   # SSL handshake timeout (separate from read)
                read=60.0,      # Response body timeout
                write=10.0,     # Request body timeout
                pool=10.0,      # Connection pool timeout
            ),
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
        )

    def __del__(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    @property
    def available(self) -> bool:
        return bool(self.config.api_key)

    def chat(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        if not self.available:
            raise RuntimeError("LLM not available: no API key")
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": kwargs.get("model", self.config.model),
            "messages": messages,
            "temperature": kwargs.get("temperature", self.config.temperature),
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
        }
        try:
            resp = self._client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if not content:
                logger.warning("LLM returned empty content: %s", json.dumps(data, ensure_ascii=False)[:300])
                raise RuntimeError("LLM returned empty content")
            return content.strip()
        except httpx.HTTPStatusError as e:
            logger.error("LLM HTTP error %s: %s", e.response.status_code, e.response.text[:200])
            raise RuntimeError(f"LLM request failed: {e.response.status_code}") from e
        except (httpx.RequestError, KeyError, IndexError) as e:
            logger.error("LLM request error: %s", e)
            raise RuntimeError(f"LLM request error: {e}") from e

    def chat_json(self, messages: list[dict[str, str]], **kwargs: Any) -> dict:
        raw = self.chat(messages, **kwargs)
        text = raw.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines)
        return json.loads(text)