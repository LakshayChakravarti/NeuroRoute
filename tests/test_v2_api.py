import pytest
from pydantic import SecretStr

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api import main
from core.providers import GeminiSettings, InferenceResult, TokenUsage


client = TestClient(main.app, base_url="http://localhost", client=("127.0.0.1", 50000))


def test_published_benchmark_without_credentials(monkeypatch):
    monkeypatch.setattr(main, "_settings", lambda: None)
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/system").json()["live_enabled"] is False
    evidence = client.get("/api/benchmark").json()
    assert evidence["summary"]["completed_prompt_pairs"] == 12
    assert evidence["stable_tests_passed"] == 113
    csv = client.get("/api/benchmark.csv")
    assert csv.status_code == 200 and "text/csv" in csv.headers["content-type"]
    assert len(evidence["attempts"]) == 25
    assert client.post("/api/inference", json={"prompt": "Test"}).status_code == 503


def test_live_mode_requires_opt_in_and_blocks_other_origins(monkeypatch):
    monkeypatch.setattr(main, "_settings", lambda: GeminiSettings(api_key=SecretStr("test-key")))
    monkeypatch.delenv("NEUROROUTE_V2_LIVE", raising=False)
    assert client.post("/api/inference", json={"prompt": "Test"}).status_code == 503
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    assert client.post(
        "/api/inference", headers={"Origin": "https://example.org"}, json={"prompt": "Test"},
    ).status_code == 403
    remote = TestClient(main.app, base_url="http://localhost", client=("192.0.2.1", 50000))
    assert remote.post("/api/inference", json={"prompt": "Test"}).status_code == 403


def test_validation_does_not_echo_input():
    response = client.post("/api/inference", json={"prompt": "private value", "confidence_threshold": 2})
    assert response.status_code == 422
    assert "private value" not in response.text


def test_route_executes_real_plan_with_fake_provider(monkeypatch, tmp_path):
    class StubProvider:
        def __init__(self, settings):
            pass

        def generate(self, role, prompt, *, config=None):
            assert role == "fast"
            assert '"(18 + 6) * 3": "72"' in prompt
            return InferenceResult(
                role=role, model_id="fixture-fast", text="72", latency_ms=10,
                usage=TokenUsage(total_tokens=14),
            )

        def close(self):
            pass

    monkeypatch.setattr(main, "GeminiProvider", StubProvider)
    monkeypatch.setattr(main, "METRICS_DIRECTORY", tmp_path / "history")
    monkeypatch.setattr(main, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(main, "_settings", lambda: GeminiSettings(api_key=SecretStr("fixture-key")))
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    monkeypatch.setenv("NEUROROUTE_ENABLE_LIVE", "true")
    response = client.post(
        "/api/inference", headers={"Origin": "http://127.0.0.1:5173"},
        json={"prompt": "Calculate (18 + 6) * 3.", "confidence_threshold": 0.7},
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["final_response"] == "72"
    assert result["calculations"] == {"(18 + 6) * 3": "72"}
    assert result["metrics"]["selected_path"] == ["CALCULATOR", "FAST_MODEL"]
    history = client.get("/api/history").json()
    assert [row["run_id"] for row in history] == [result["metrics"]["run_id"]]
    assert "prompt" not in history[0]
    assert client.get(f"/api/metrics/{history[0]['run_id']}").json() == result["metrics"]
    assert client.get("/api/metrics/00000000-0000-0000-0000-000000000000").status_code == 404
