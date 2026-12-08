import importlib.util
import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api import main
from core.providers import InferenceResult


HOST = "neuroroute-wea1.onrender.com"
ORIGIN = f"https://{HOST}"
PROMPT = {"prompt": "Calculate (18 + 6) * 3."}


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    monkeypatch.setenv("NEUROROUTE_PUBLIC_HOSTS", HOST)
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    monkeypatch.setenv("NEUROROUTE_ENABLE_LIVE", "true")
    monkeypatch.delenv("NEUROROUTE_HOSTED_LIVE", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "mocked-provider-key")
    spec = importlib.util.spec_from_file_location("hosted_test_app", main.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    calls = []

    class Provider:
        def __init__(self, settings):
            pass

        def generate(self, role, prompt, *, config=None):
            calls.append(role)
            return InferenceResult(role=role, model_id="mock-fast", text="72", latency_ms=1)

        def close(self):
            pass

    monkeypatch.setattr(module, "GeminiProvider", Provider)
    monkeypatch.setattr(module, "METRICS_DIRECTORY", tmp_path / "metrics")
    # Render terminates HTTPS at its proxy and sends HTTP to Uvicorn.
    with TestClient(module.app, base_url=f"http://{HOST}", client=("192.0.2.8", 8080)) as client:
        yield module, client, calls


def test_hosted_live_requires_both_flags_and_credentials(hosted, monkeypatch):
    module, client, calls = hosted
    assert client.get("/api/system").json()["live_enabled"] is False
    assert client.post("/api/inference", headers={"Origin": ORIGIN}, json=PROMPT).status_code == 403
    monkeypatch.setenv("NEUROROUTE_HOSTED_LIVE", "1")
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "0")
    assert client.get("/api/system").json()["live_enabled"] is False
    assert client.post("/api/inference", headers={"Origin": ORIGIN}, json=PROMPT).status_code == 503
    monkeypatch.setenv("NEUROROUTE_V2_LIVE", "1")
    monkeypatch.setattr(module, "_settings", lambda: None)
    assert client.get("/api/system").json()["live_enabled"] is False
    assert not calls


def test_render_stream_and_shared_hosted_limit(hosted, monkeypatch):
    module, client, calls = hosted
    monkeypatch.setenv("NEUROROUTE_HOSTED_LIVE", "1")
    monkeypatch.setattr(module, "_HOSTED_REQUEST_LIMIT", 1)
    now = [100.0]
    monkeypatch.setattr(module, "monotonic", lambda: now[0])
    assert client.get("/api/system").json()["live_enabled"] is True
    for headers in ({}, {"Origin": f"http://{HOST}"}, {"Origin": "https://example.org"},
                    {"Origin": ORIGIN, "Sec-Fetch-Site": "cross-site"}):
        assert client.post("/api/inference/stream", headers=headers, json=PROMPT).status_code == 403
    assert client.post("/api/inference/stream", headers={"Host": "example.org", "Origin": ORIGIN},
                       json=PROMPT).status_code == 400
    response = client.post("/api/inference/stream", headers={"Origin": ORIGIN}, json=PROMPT)
    assert response.status_code == 200
    terminal = json.loads(response.text.splitlines()[-1])
    assert terminal["data"]["result"]["final_response"] == "72"
    assert not module.METRICS_DIRECTORY.exists()
    for path in ("/api/inference", "/api/arena/stream"):
        limited = client.post(path, headers={"Origin": ORIGIN}, json=PROMPT)
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) > 0
    assert calls == ["fast"]
    now[0] += module._HOSTED_WINDOW_SECONDS
    assert client.post("/api/inference", headers={"Origin": ORIGIN}, json=PROMPT).status_code == 200
    assert calls == ["fast", "fast"]
