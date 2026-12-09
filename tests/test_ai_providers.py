"""Тесты AI-провайдера и фасада AIClient: маппинг ответов/ошибок, guard, runtime-смена.

Сеть не трогаем: подменяем httpx-клиент провайдера и router.chat фасада.
"""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.ai.ai_types import AIProviderError, AIResult
from src.infrastructure.ai.providers import OpenAICompatibleProvider
from src.infrastructure.config.settings import Settings


def _settings(**kw) -> Settings:
    return Settings(bot_token="t", _env_file=None, **kw)


def _response(content="hello", prompt=3, comp=2):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=comp),
    )


class _Completions:
    def __init__(self, response=None, error=None):
        self._response, self._error = response, error

    async def create(self, **kwargs):
        if self._error:
            raise self._error
        return self._response


def _fake_client(response=None, error=None, health_ok=True) -> SimpleNamespace:
    client = SimpleNamespace()
    client.chat = SimpleNamespace(completions=_Completions(response, error))

    async def _list():
        if not health_ok:
            raise RuntimeError("down")
        return None

    client.models = SimpleNamespace(list=_list)
    client.close = AsyncMock()
    return client


def _provider(**kw) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        "routerai", kw.pop("settings", _settings()),
        api_key=kw.pop("api_key", "k"), base_url=kw.pop("base_url", None),
        model=kw.pop("model", "m"), proxy=kw.pop("proxy", None),
        smart_model=kw.pop("smart_model", None),
    )


async def test_chat_success_maps_tokens():
    prov = _provider()
    prov._client = _fake_client(_response("hi", 3, 2))
    result = await prov.chat([{"role": "user", "content": "x"}], temperature=0.7, max_tokens=100)
    assert result.text == "hi" and result.input_tokens == 3 and result.output_tokens == 2


async def test_chat_empty_response_raises():
    prov = _provider()
    prov._client = _fake_client(_response(""))
    with pytest.raises(AIProviderError):
        await prov.chat([], temperature=0.7, max_tokens=100)


async def test_chat_not_configured_raises():
    prov = _provider(api_key="")  # нет ключа и нет клиента
    assert prov.configured is False
    assert prov._client_instance() is None
    with pytest.raises(AIProviderError, match="not configured"):
        await prov.chat([], temperature=0.7, max_tokens=100)


async def test_chat_quota_error_not_retryable():
    class _E(Exception):
        status_code = 429

    prov = _provider()
    prov._client = _fake_client(error=_E("insufficient_quota"))
    with pytest.raises(AIProviderError) as ei:
        await prov.chat([], temperature=0.7, max_tokens=100)
    assert ei.value.retryable is False  # billing/quota → не ретраим


async def test_chat_generic_error_retryable():
    prov = _provider()
    prov._client = _fake_client(error=ValueError("boom"))
    with pytest.raises(AIProviderError) as ei:
        await prov.chat([], temperature=0.7, max_tokens=100)
    assert ei.value.retryable is True


def test_select_model_prefers_smart_for_long():
    prov = _provider(model="fast", smart_model="smart")
    assert prov._select_model(1000) == "smart"
    assert prov._select_model(10) == "fast"


async def test_update_credentials_recreates_client():
    prov = _provider()
    prov._client = _fake_client()
    await prov.update_credentials(api_key="new")
    assert prov._api_key == "new" and prov._client is None


async def test_health_true_false():
    prov = _provider()
    prov._client = _fake_client(health_ok=True)
    assert await prov.health() is True
    prov._client = _fake_client(health_ok=False)
    assert await prov.health() is False


async def test_close_closes_client():
    prov = _provider()
    fake = _fake_client()
    prov._client = fake
    await prov.close()
    fake.close.assert_awaited()


# ─── AIClient (фасад) ───

def _client(**kw) -> AIClient:
    return AIClient(_settings(**kw))


async def test_facade_chat_returns_text(monkeypatch):
    client = _client()

    async def fake(messages, *, temperature, max_tokens):
        return AIResult("hello", "routerai", model="m")

    monkeypatch.setattr(client._router, "chat", fake)
    assert await client.chat([{"role": "user", "content": "x"}]) == "hello"


async def test_facade_chat_disabled_raises():
    client = _client(ai_enabled=False)
    with pytest.raises(RuntimeError, match="отключён"):
        await client.chat([{"role": "user", "content": "x"}])


async def test_facade_free_chat_includes_history(monkeypatch):
    client = _client()
    captured = {}

    async def fake(messages, *, temperature, max_tokens):
        captured["messages"] = messages
        return AIResult("ok", "routerai")

    monkeypatch.setattr(client._router, "chat", fake)
    await client.free_chat_with_usage("hi", history=[{"role": "assistant", "content": "prev"}])
    roles = [m["role"] for m in captured["messages"]]
    assert roles[0] == "system" and roles[-1] == "user" and "assistant" in roles


async def test_generate_lesson_valid(monkeypatch):
    client = _client()
    payload = json.dumps({"title": "T", "content": "C",
                          "tests": [{"question": "q", "options": ["a", "b"], "correct": 0}]})

    async def fake_chat(messages, temperature=0.7, max_tokens=500, *, mode=""):
        return payload

    monkeypatch.setattr(client, "chat", fake_chat)
    data = await client.generate_lesson("topic")
    assert data is not None and data["title"] == "T"


async def test_generate_lesson_invalid_returns_none(monkeypatch):
    client = _client()

    async def fake_chat(*a, **k):
        return "не json"

    monkeypatch.setattr(client, "chat", fake_chat)
    assert await client.generate_lesson("topic") is None


async def test_update_routerai_resets_state():
    client = _client()
    adapter = client._router.adapters["routerai"]
    adapter.state.cooldown_until = 999.0
    await client.update_routerai(api_key="newkey")
    assert adapter.state.cooldown_until == 0.0
    assert client._routerai._api_key == "newkey"


async def test_router_snapshot_and_close():
    client = _client()
    snap = client.router_snapshot()
    assert snap["primary"] == "routerai"
    client._routerai._client = _fake_client()
    await client.close()  # закрывает провайдера без ошибок
