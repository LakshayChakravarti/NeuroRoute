import json

import pytest
from pydantic import SecretStr

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api import main
from benchmarks.dataset import CASES
from core.executor import ExecutionEngine
from core.events import ExecutionCancelled
from core.planner import POLICIES, PolicyName
from core.providers import GeminiSettings, InferenceResult, ProviderError, TokenUsage


COMPLEX = (
    "Compare three warehouse migration scenarios, justify the trade-offs, and evaluate edge cases. "
    "First estimate downtime for each, then use the result to rank the options. "
    "The output must include a table and stay under 400 words."
)


class Provider:
    def __init__(self, *, missing=False, failing=False):
        self.calls = []
        self.missing = missing
        self.failing = failing
        self.prepared = False

    def discover_models(self):
        return ["test-fast", "test-advanced", "test-verifier"]

    def resolve_models(self, models):
        assert models == self.discover_models()
        self.prepared = True

    def generate(self, role, prompt, *, config=None):
        self.calls.append((role, prompt))
        if self.failing:
            raise ProviderError("timeout", "raw detail", model_id="test-model")
        answer = '{"score":0.4,"explanation":"Missing detail","issues":[]}' if role == "verifier" else "72"
        return InferenceResult(
            role=role, model_id=f"test-{role}", text=answer, latency_ms=1,
            usage=None if self.missing else TokenUsage(total_tokens=20),
        )

    def close(self):
        pass


@pytest.fixture
def local(monkeypatch, tmp_path):
    provider = Provider()
    monkeypatch.setattr(main, "GeminiProvider", lambda _settings: provider)
    monkeypatch.setattr(main, "_settings", lambda: GeminiSettings(api_key=SecretStr("fixture-only")))
    monkeypatch.setattr(main, "METRICS_DIRECTORY", tmp_path)
    monkeypatch.setattr(main, "PRICING_PATH", tmp_path / "absent.json")
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    monkeypatch.setenv("NEUROROUTE_ENABLE_LIVE", "true")
    return TestClient(main.app, base_url="http://localhost", client=("127.0.0.1", 32000)), provider


def test_event_order_and_metrics_match_sync_result():
    provider = Provider()
    events = []
    result = ExecutionEngine(provider).run("Calculate (18 + 6) * 3.", on_event=events.append)
    assert [event.type for event in events] == [
        "execution_started", "complexity_assessed", "plan_generated",
        "node_started", "node_completed", "node_started", "node_completed",
        "confidence_evaluated", "execution_completed",
    ]
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    assert {event.execution_id for event in events} == {result.metrics.run_id}
    assert [event.data["trace"] for event in events if event.type == "node_completed"] == result.traces
    assert result.plan.policy is None
    assert provider.calls[0][0] == "fast"


def test_terminal_failure_and_skipped_dependency():
    provider = Provider()
    events = []
    result = ExecutionEngine(provider).run("Calculate 12 / 0.", on_event=events.append)
    assert [event.type for event in events][-3:] == ["node_failed", "node_skipped", "execution_failed"]
    assert events[-1].data["result"] == result
    assert not provider.calls and not result.metrics.success


def test_disconnect_stops_before_next_model_call():
    provider = Provider()

    def disconnect(event):
        if event.type == "node_started" and event.data["node_type"] == "FAST_MODEL":
            raise ExecutionCancelled()

    with pytest.raises(ExecutionCancelled):
        ExecutionEngine(provider).run("Calculate (18 + 6) * 3.", on_event=disconnect)
    assert not provider.calls


def test_policy_caps_routing_and_adds_real_review():
    provider = Provider()
    engine = ExecutionEngine(provider)
    budget = engine.run(COMPLEX, policy=POLICIES[PolicyName.BUDGET])
    assert [role for role, _ in provider.calls] == ["advanced"]
    assert any("no verifier slot" in warning for warning in budget.warnings)
    provider.calls.clear()
    speed = engine.run(COMPLEX, policy=POLICIES[PolicyName.SPEED])
    assert [role for role, _ in provider.calls] == ["fast", "verifier"]
    assert speed.plan.limits.max_escalations == 0
    provider.calls.clear()
    events = []
    quality = engine.run("Compare rail and road freight for a small warehouse.",
                         policy=POLICIES[PolicyName.QUALITY], on_event=events.append)
    assert [role for role, _ in provider.calls] == ["fast", "verifier", "advanced"]
    assert quality.plan.limits.confidence_threshold == 0.9
    assert quality.metrics.escalation_count == 1
    assert sum(event.type == "escalation_triggered" for event in events) == 1


def test_stream_serializes_real_events_and_sanitizes_provider_failures(local):
    client, provider = local
    provider.failing = True
    response = client.post("/api/inference/stream", json={"prompt": "What is the capital of Japan?"})
    events = [json.loads(line) for line in response.iter_lines()]
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert events[-1]["type"] == "execution_failed"
    trace = next(event["data"]["trace"] for event in events if event["type"] == "node_failed")
    assert trace["error"] == "Gemini request failed (timeout)."
    assert trace["model_id"] == "test-model"
    assert "raw detail" not in response.text


def test_arena_runs_in_order_and_keeps_published_and_history_separate(local):
    client, provider = local
    response = client.post("/api/arena/stream", json={"prompt": CASES["arithmetic"].prompt, "policy": "budget"})
    events = [json.loads(line) for line in response.iter_lines()]
    assert events[-1]["type"] == "execution_completed"
    arena = events[-1]["data"]["arena"]
    assert provider.calls[0] == ("advanced", CASES["arithmetic"].prompt)
    assert provider.prepared
    assert provider.calls[1][0] == "fast" and '"(18 + 6) * 3": "72"' in provider.calls[1][1]
    assert [event["data"]["pipeline"] for event in events if event["type"] == "pipeline_started"] == ["fixed", "adaptive"]
    assert arena["fixed"]["grade"] == arena["adaptive"]["grade"] == "pass"
    assert arena["differences"]["reported_tokens_percent"] == 0
    assert arena["differences"]["tool_invocations"] == 1
    assert client.get("/api/history").json() == []


def test_arena_omits_unknown_token_change_and_failed_comparisons(local):
    client, provider = local
    provider.missing = True
    payload = {"prompt": "What is the capital of Japan?"}
    result = [json.loads(line) for line in client.post("/api/arena/stream", json=payload).iter_lines()][-1]
    assert result["data"]["arena"]["differences"]["reported_tokens_percent"] is None
    provider.failing = True
    result = [json.loads(line) for line in client.post("/api/arena/stream", json=payload).iter_lines()][-1]
    assert result["type"] == "execution_failed"
    assert result["data"]["arena"]["differences"] is None


def test_live_routes_respect_read_only_and_validate_policy(local, monkeypatch):
    client, provider = local
    monkeypatch.delenv("NEUROROUTE_V2_LIVE")
    for path in ("/api/inference", "/api/inference/stream", "/api/arena/stream"):
        assert client.post(path, json={"prompt": "Hello"}).status_code == 503
        assert client.post(path, json={"prompt": "Hello", "policy": "unknown"}).status_code == 422
    assert len(client.get("/api/policies").json()) == 4
    assert client.get("/api/benchmark").json()["summary"]["completed_prompt_pairs"] == 12
    assert not provider.calls
