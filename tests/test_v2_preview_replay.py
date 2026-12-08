import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from pydantic import SecretStr

from api import frontend, main
from core.providers import GeminiSettings, ProviderError

client = TestClient(main.app, base_url="http://localhost", client=("127.0.0.1", 32000))


def test_read_only_preview_uses_planner_without_touching_provider(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Preview touched settings, provider, or execution")

    for name in ("_settings", "_engine", "GeminiProvider", "ExecutionEngine"):
        monkeypatch.setattr(main, name, forbidden)
    monkeypatch.delenv("NEUROROUTE_V2_LIVE", raising=False)
    response = client.post("/api/preview", json={
        "prompt": "Calculate (18 + 6) * 3.", "policy": "balanced", "confidence_threshold": 0.84,
    })
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["assessment"]["signals"]["mathematics"] > 0
    assert [node["type"] for node in body["plan"]["nodes"]][:2] == ["CALCULATOR", "FAST_MODEL"]
    assert body["plan"]["limits"]["confidence_threshold"] == 0.84
    plans = {plan["policy"]["name"]: plan for plan in body["alternatives"]}
    assert len(plans) == 4
    assert plans["balanced"] == body["plan"]
    assert len({plan["limits"]["max_model_calls"] for plan in plans.values()}) > 1
    assert not {"metrics", "traces", "final_response"} & body.keys()


def test_preview_rejects_invalid_input_without_echoing_prompt():
    response = client.post("/api/preview", json={"prompt": "test-private-text", "confidence_threshold": 2})
    assert response.status_code == 422
    assert "test-private-text" not in response.text


def test_replay_uses_curated_published_attempts(monkeypatch):
    monkeypatch.setattr(main, "_settings", lambda: None)
    body = client.get("/api/replay").json()
    published = client.get("/api/benchmark").json()
    assert body["run_id"] == published["run_id"]
    assert body["detail"] == "attempt_order_only"
    paths = {
        "capital": ["FAST_MODEL"], "arithmetic": ["CALCULATOR", "FAST_MODEL"],
        "leave": ["RETRIEVAL", "FAST_MODEL"], "migration": ["ADVANCED_MODEL", "VERIFIER"],
    }
    assert {row["attempt"]["prompt_id"]: row["attempt"]["path"] for row in body["examples"]} == paths
    for row in body["examples"]:
        assert row["attempt"] in published["attempts"]
        assert row["attempt"]["escalations"] == 0


def test_production_assets_navigation_and_api_errors(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>workspace</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("export {};", encoding="utf-8")
    monkeypatch.setattr(frontend, "DIST", tmp_path)
    for path in ("/", "/playground", "/graph"):
        assert client.get(path).text == "<html>workspace</html>"
    assert client.head("/").status_code == 200
    assert client.get("/assets/app.js").text == "export {};"
    assert client.get("/assets/missing.js").status_code == 404
    assert client.get("/openapi.json").json()["info"]["title"] == "NeuroRoute V2"
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/nonexistent").json() == {"detail": "Not Found"}
    assert client.get("/api/preview").status_code == 405


def test_arena_discovery_quota_is_sanitized_and_not_retried(monkeypatch):
    calls = []

    class LimitedProvider:
        def resolve_models(self, models):
            pytest.fail("Discovery failure must stop model resolution")

        def discover_models(self):
            calls.append("discover")
            raise ProviderError("quota_exhausted", "private diagnostic", status_code=429)

        def close(self):
            calls.append("close")

    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    monkeypatch.setenv("NEUROROUTE_ENABLE_LIVE", "1")
    monkeypatch.setattr(main, "_settings", lambda: GeminiSettings(api_key=SecretStr("fixture")))
    monkeypatch.setattr(main, "GeminiProvider", lambda _settings: LimitedProvider())
    response = client.post("/api/arena/stream", json={"prompt": "Calculate (18 + 6) * 3."})
    assert response.status_code == 200
    terminal = json.loads(response.text.splitlines()[-1])
    assert terminal["type"] == "execution_failed"
    assert terminal["data"]["quota_limited"] is True
    assert "private diagnostic" not in response.text
    assert calls == ["discover", "close"]
