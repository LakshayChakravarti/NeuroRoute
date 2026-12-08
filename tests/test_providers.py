from unittest.mock import Mock

import httpx
import pytest
from google.genai import errors, types
from pydantic import SecretStr

from core.providers import GeminiProvider, GeminiSettings, ProviderError


@pytest.fixture
def provider(monkeypatch):
    client = Mock()
    monkeypatch.setattr("core.providers.genai.Client", Mock(return_value=client))
    return GeminiProvider(GeminiSettings(api_key=SecretStr("test-secret")))


def test_discover_and_invoke_each_role(provider):
    provider.client.models.list.return_value = [
        types.Model(name="models/gemini-test-flash", supported_actions=["generateContent"]),
        types.Model(name="models/gemini-test-pro", supported_actions=["generateContent"]),
        types.Model(name="models/embedding", supported_actions=["embedContent"]),
    ]
    provider.client.models.generate_content.return_value = types.GenerateContentResponse(
        model_version="version-001",
        candidates=[types.Candidate(content=types.Content(parts=[types.Part(text="4")]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=8, candidates_token_count=1, total_token_count=9,
        ),
    )
    results = [provider.generate(role, "2 + 2") for role in ("fast", "advanced", "verifier")]
    assert [result.model_id for result in results] == [
        "gemini-test-flash", "gemini-test-pro", "gemini-test-pro",
    ]
    assert all(result.text == "4" and result.latency_ms >= 0 for result in results)
    assert results[0].usage.total_tokens == 9
    assert results[0].usage.cached_tokens is None
    assert results[0].model_version == "version-001"
    assert provider.client.models.generate_content.call_count == 3
    provider.client.models.list.assert_called_once()


def test_models_can_share_one_id(provider):
    assert set(provider.resolve_models(["gemini-test-flash"]).values()) == {"gemini-test-flash"}


def test_discovery_prefers_stable_versioned_text_models(provider):
    assert provider.resolve_models([
        "gemini-omni-1.2-flash", "gemini-flash-latest", "gemini-3.5-flash",
        "gemini-4-pro-preview", "gemini-pro-latest", "gemini-3.5-pro",
    ]) == {
        "fast": "gemini-3.5-flash",
        "advanced": "gemini-3.5-pro",
        "verifier": "gemini-3.5-pro",
    }


def test_configured_models(provider):
    provider.settings.fast_model = "custom-1"
    provider.settings.advanced_model = "custom-2"
    provider.settings.verifier_model = "custom-3"
    assert provider.resolve_models(["custom-1", "custom-2", "custom-3"]) == {
        "fast": "custom-1", "advanced": "custom-2", "verifier": "custom-3",
    }
    with pytest.raises(ProviderError) as raised:
        provider.resolve_models(["custom-1", "custom-2"])
    assert raised.value.category == "model_unavailable"


@pytest.mark.parametrize(
    ("exception", "category"),
    [
        (errors.ClientError(400, {"error": {"message": "API key not valid: test-secret"}}), "authentication"),
        (errors.ClientError(429, {"error": {"message": "Rate limit: test-secret"}}), "rate_limit"),
        (errors.ClientError(429, {"error": {"message": "Quota exhausted: test-secret"}}), "quota_exhausted"),
        (errors.ClientError(404, {"error": {"message": "test-secret"}}), "model_unavailable"),
        (errors.ServerError(500, {"error": {"message": "test-secret"}}), "api_error"),
        (httpx.ReadTimeout("test-secret"), "timeout"),
        (httpx.ConnectError("test-secret"), "connection"),
    ],
)
def test_api_errors_are_safe(provider, exception, category, caplog):
    provider.resolve_models(["gemini-test-flash"])
    provider.client.models.generate_content.side_effect = exception
    with pytest.raises(ProviderError) as raised:
        provider.generate("fast", "2 + 2")
    error = raised.value
    assert error.category == category
    assert error.model_id == "gemini-test-flash"
    assert error.latency_ms >= 0
    assert "test-secret" not in str(error)
    assert "model=gemini-test-flash" in caplog.text
    assert f"upstream_status={error.status_code}" in caplog.text
    assert f"category={category} description={error}" in caplog.text
    assert "test-secret" not in caplog.text


def test_discovery_error_logs_status_without_raw_details(provider, caplog):
    provider.client.models.list.side_effect = errors.ServerError(503, {"error": {"message": "test-secret"}})
    with pytest.raises(ProviderError, match="upstream server error"):
        provider.discover_models()
    assert "discovery failed model=None upstream_status=503 category=api_error" in caplog.text
    assert "test-secret" not in caplog.text


def test_empty_response(provider):
    provider.resolve_models(["gemini-test-flash"])
    provider.client.models.generate_content.return_value = types.GenerateContentResponse()
    with pytest.raises(ProviderError) as raised:
        provider.generate("fast", "2 + 2")
    assert raised.value.category == "empty_response"


def test_missing_key(monkeypatch):
    monkeypatch.setattr("core.providers.load_dotenv", lambda path: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ProviderError) as raised:
        GeminiSettings.from_env()
    assert raised.value.category == "configuration"
