import asyncio
import json
import time
from typing import Any, Dict, Optional
from google import genai
from google.genai import types

from backend.core.config import get_settings
from backend.core.logging import logger


class ResilientGeminiClient:
    """
    Configurable Gemini JSON client using settings.GEMINI_MODEL (default gemini-3.5-flash-lite),
    with async timeouts, bounded retries, and a circuit breaker.
    """

    def __init__(self, failure_threshold: int = 5, reset_seconds: int = 120):
        self._client = None
        self._failure_count = 0
        self._circuit_open_until = 0.0
        self._failure_threshold = failure_threshold
        self._reset_seconds = reset_seconds

    def _get_client(self):
        settings = get_settings()
        key = (settings.GEMINI_API_KEY or "").strip()
        if not key or "your_" in key:
            return None
        if self._client is None:
            try:
                self._client = genai.Client(api_key=key)
            except Exception as exc:
                logger.warning(f"Failed to initialize Gemini Client: {exc}")
                return None
        return self._client

    def is_available(self) -> bool:
        if time.monotonic() < self._circuit_open_until:
            return False
        return self._get_client() is not None

    async def generate_json(self, prompt: str, model_override: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if not self.is_available():
            return None

        settings = get_settings()
        client = self._get_client()
        model_name = model_override or settings.GEMINI_MODEL

        for attempt in range(2):
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                        ),
                    ),
                    timeout=settings.GEMINI_TIMEOUT_SECONDS,
                )
                data = json.loads(resp.text)
                self._failure_count = 0
                return data if isinstance(data, dict) else None
            except Exception as exc:
                self._failure_count += 1
                if self._failure_count >= self._failure_threshold:
                    self._circuit_open_until = time.monotonic() + self._reset_seconds
                    logger.warning(f"Gemini circuit breaker opened for {self._reset_seconds}s: {exc}")
                    break
                if attempt == 0:
                    await asyncio.sleep(0.4)
        return None


llm_client = ResilientGeminiClient()
