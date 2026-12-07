"""Provider-agnostic LLM client with retries, backoff, and token/cost telemetry."""

from __future__ import annotations

import json
import random
import time
from collections.abc import Callable
from typing import Any

import httpx
from pydantic import BaseModel

from docverify.core.config import LLMProvider, Settings, get_settings
from docverify.core.logging import get_logger
from docverify.core.schemas import LLMCallMetrics

logger = get_logger(__name__)

# Approximate USD per 1M tokens (input, output) for cost tracking in evals.
MODEL_COST_PER_1M_TOKENS: dict[str, tuple[float, float]] = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
}

PROVIDER_ENDPOINTS: dict[str, str] = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}

DEFAULT_MODELS: dict[str, str] = {
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "mock": "mock-baseline-v1",
}

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class LLMClientError(RuntimeError):
    """Raised when an LLM call fails after exhausting retries or due to misconfiguration."""


class LLMResponse(BaseModel):
    """Normalized completion payload and usage metrics."""

    content: str
    metrics: LLMCallMetrics


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate USD cost from token counts using known provider pricing."""
    in_rate, out_rate = MODEL_COST_PER_1M_TOKENS.get(model, (0.0, 0.0))
    cost = (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000.0
    return round(cost, 8)


class LLMClient:
    """Thin provider-agnostic chat completion client supporting Groq, OpenAI, and Mock."""

    def __init__(
        self,
        settings: Settings | None = None,
        provider: LLMProvider | None = None,
        model: str | None = None,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        mock_fn: Callable[[str, str], str] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings or get_settings()
        self.provider: LLMProvider = provider or self._settings.llm_provider
        self.model: str = model or (
            DEFAULT_MODELS[self.provider]
            if provider and provider != self._settings.llm_provider
            else self._settings.llm_model
        )
        self.temperature = self._settings.llm_temperature
        self.timeout_seconds = self._settings.llm_timeout_seconds
        self.max_retries = self._settings.llm_max_retries
        self._api_key = api_key or self._resolve_api_key()
        self._transport = transport
        self._mock_fn = mock_fn
        self._sleep_fn = sleep_fn

    def _resolve_api_key(self) -> str | None:
        if self.provider == "groq" and self._settings.groq_api_key:
            return self._settings.groq_api_key.get_secret_value()
        if self.provider == "openai" and self._settings.openai_api_key:
            return self._settings.openai_api_key.get_secret_value()
        if self.provider == "gemini" and self._settings.gemini_api_key:
            return self._settings.gemini_api_key.get_secret_value()
        return None

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        json_mode: bool = True,
        max_tokens: int = 2048,
    ) -> LLMResponse:
        """Execute a chat completion with exponential backoff retries and telemetry."""
        if self.provider == "mock":
            return self._complete_mock(system_prompt, user_prompt)

        if not self._api_key:
            raise LLMClientError(
                f"Missing API key for provider '{self.provider}'. "
                "Set GROQ_API_KEY / OPENAI_API_KEY in .env or use provider='mock'."
            )

        endpoint = PROVIDER_ENDPOINTS[self.provider]
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        return self._send_with_retries(endpoint, headers, payload)

    def _send_with_retries(
        self,
        endpoint: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> LLMResponse:
        last_error: Exception | None = None
        start_time = time.perf_counter()

        with httpx.Client(timeout=self.timeout_seconds, transport=self._transport) as client:
            for attempt in range(1, self.max_retries + 2):
                try:
                    resp = client.post(endpoint, headers=headers, json=payload)
                    if resp.status_code in _RETRYABLE_STATUS_CODES:
                        raise httpx.HTTPStatusError(
                            f"Retryable status {resp.status_code}",
                            request=resp.request,
                            response=resp,
                        )
                    resp.raise_for_status()
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    prompt_tokens = int(usage.get("prompt_tokens", 0))
                    completion_tokens = int(usage.get("completion_tokens", 0))
                    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens))
                    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
                    cost_usd = estimate_cost_usd(self.model, prompt_tokens, completion_tokens)
                    metrics = LLMCallMetrics(
                        provider=self.provider,
                        model=self.model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        latency_ms=latency_ms,
                        cost_usd=cost_usd,
                        attempts=attempt,
                    )
                    self._log_call(metrics)
                    return LLMResponse(content=content, metrics=metrics)
                except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                    last_error = exc
                    is_retryable_http = (
                        isinstance(exc, httpx.HTTPStatusError)
                        and exc.response.status_code in _RETRYABLE_STATUS_CODES
                    )
                    is_transport_err = isinstance(exc, (httpx.TimeoutException, httpx.NetworkError))
                    if attempt > self.max_retries or not (is_retryable_http or is_transport_err):
                        break
                    delay = min(2.0 ** (attempt - 1), 8.0) + random.uniform(0.0, 0.25)
                    logger.warning(
                        "LLM request transient failure; retrying",
                        extra={
                            "event": "llm_retry",
                            "provider": self.provider,
                            "model": self.model,
                            "attempt": attempt,
                            "delay_s": round(delay, 2),
                            "error": str(exc),
                        },
                    )
                    self._sleep_fn(delay)

        raise LLMClientError(
            f"LLM call failed for {self.provider}/{self.model} after retries: {last_error}"
        ) from last_error

    def _complete_mock(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        start_time = time.perf_counter()
        if self._mock_fn is not None:
            content = self._mock_fn(system_prompt, user_prompt)
        else:
            content = json.dumps({"fields": {}})
        prompt_tokens = max(1, (len(system_prompt) + len(user_prompt)) // 4)
        completion_tokens = max(1, len(content) // 4)
        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        metrics = LLMCallMetrics(
            provider="mock",
            model=self.model if self.model else DEFAULT_MODELS["mock"],
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=latency_ms,
            cost_usd=0.0,
            attempts=1,
        )
        self._log_call(metrics)
        return LLMResponse(content=content, metrics=metrics)

    def _log_call(self, metrics: LLMCallMetrics) -> None:
        logger.info(
            "LLM call completed",
            extra={
                "event": "llm_call",
                "provider": metrics.provider,
                "model": metrics.model,
                "prompt_tokens": metrics.prompt_tokens,
                "completion_tokens": metrics.completion_tokens,
                "total_tokens": metrics.total_tokens,
                "latency_ms": metrics.latency_ms,
                "cost_usd": metrics.cost_usd,
                "attempts": metrics.attempts,
            },
        )
