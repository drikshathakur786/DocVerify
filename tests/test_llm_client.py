"""Tests for the provider-agnostic LLMClient wrapper."""

from __future__ import annotations

import json

import httpx
import pytest

from docverify.core.config import Settings
from docverify.core.llm import LLMClient, LLMClientError, estimate_cost_usd


def test_llm_client_retries_and_tracks_metrics() -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        body = json.loads(request.content.decode("utf-8"))
        assert body["temperature"] == 0.0
        assert body["model"] == "llama-3.3-70b-versatile"
        if attempts["count"] < 3:
            return httpx.Response(429, json={"error": "rate_limit"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"fields": {}}'}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
            },
        )

    settings = Settings(
        _env_file=None,
        DOCVERIFY_LLM_PROVIDER="groq",
        DOCVERIFY_LLM_MAX_RETRIES=3,
        GROQ_API_KEY="test-key",
    )
    client = LLMClient(
        settings=settings,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _s: None,
    )
    resp = client.complete("sys", "user")
    assert resp.content == '{"fields": {}}'
    assert resp.metrics.attempts == 3
    assert resp.metrics.total_tokens == 1500
    assert resp.metrics.cost_usd == estimate_cost_usd("llama-3.3-70b-versatile", 1000, 500)


def test_llm_client_missing_key_raises() -> None:
    settings = Settings(_env_file=None, DOCVERIFY_LLM_PROVIDER="openai", OPENAI_API_KEY=None)
    client = LLMClient(settings=settings)
    with pytest.raises(LLMClientError, match="Missing API key"):
        client.complete("sys", "user")


def test_llm_client_exhausted_retries_raises() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    settings = Settings(
        _env_file=None,
        DOCVERIFY_LLM_PROVIDER="groq",
        DOCVERIFY_LLM_MAX_RETRIES=1,
        GROQ_API_KEY="test-key",
    )
    client = LLMClient(
        settings=settings,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(LLMClientError, match="after retries"):
        client.complete("sys", "user")


def test_llm_client_supports_gemini_provider() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "generativelanguage.googleapis.com" in str(request.url)
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "gemini-2.5-flash"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"fields": {}}'}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
        )

    settings = Settings(
        _env_file=None,
        DOCVERIFY_LLM_PROVIDER="gemini",
        DOCVERIFY_LLM_MODEL="gemini-2.5-flash",
        GEMINI_API_KEY="test-gemini-key",
    )
    client = LLMClient(settings=settings, transport=httpx.MockTransport(handler))
    resp = client.complete("sys", "user")
    assert resp.metrics.provider == "gemini"
    assert resp.metrics.total_tokens == 150
