from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

import dashboard
from core.executor import ExecutionEngine
from core.providers import GeminiSettings, InferenceResult, ProviderError, TokenUsage


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _navigate(app, name):
    app.radio(key="navigation").set_value(name).run()
    assert not app.exception
    assert app.title[0].value == name


def _click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def _inference(role, prompt, *, config=None):
    if "Calculate" in prompt:
        text = "72"
    elif "employee handbook" in prompt:
        text = "Full-time employees receive 18 days of paid annual leave [employee-handbook.md#3]."
    else:
        text = "Rail freight suits bulk loads. Road freight gives the small warehouse flexible delivery."
    return InferenceResult(role=role, model_id=f"test-{role}", text=text, latency_ms=1, usage=None)


@pytest.fixture
def interface(monkeypatch, tmp_path):
    provider = Mock()
    provider.generate.side_effect = _inference
    provider_factory = Mock(return_value=provider)
    settings = GeminiSettings(
        api_key=SecretStr("dashboard-test-secret"), fast_model="test-fast",
        advanced_model="test-advanced", verifier_model="test-verifier",
    )
    monkeypatch.setattr("core.providers.GeminiSettings.from_env", lambda: settings)
    monkeypatch.setattr("core.providers.GeminiProvider", provider_factory)
    monkeypatch.setattr(dashboard, "METRICS_DIRECTORY", tmp_path / "metrics")
    monkeypatch.setattr(dashboard, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(dashboard, "BENCHMARK_PATH", tmp_path / "benchmark.csv")
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    assert not app.exception
    return app, provider, provider_factory


def test_all_navigation_sections_render_without_provider_calls(interface):
    app, _, factory = interface
    assert app.title[0].value == "Overview"
    assert any("No executions" in item.value for item in app.info)
    assert any("test-fast" in item.value for item in app.text)
    assert "dashboard-test-secret" not in str(app)
    _click(app, "Open AI Playground")
    assert app.title[0].value == "AI Playground"
    for page in ("Execution Graph", "Analytics", "Benchmark", "Overview"):
        _navigate(app, page)
    factory.assert_not_called()


def test_calculator_run_persists_and_survives_navigation(interface):
    app, provider, _ = interface
    _navigate(app, "AI Playground")
    _click(app, "Arithmetic")
    assert "Calculate" in app.text_area(key="prompt").value
    _click(app, "Run Inference")
    assert any(item.value == "72" for item in app.markdown)
    assert any("(18 + 6) * 3 = 72" in item.value for item in app.code)
    assert next(item for item in app.metric if item.label == "Tokens").value == "Unavailable"
    assert any("Estimated cost Unavailable" in item.value for item in app.caption)
    provider.generate.assert_called_once()
    _navigate(app, "Execution Graph")
    assert app.get("graphviz_chart")
    assert any("Calculator · Executed" in item.label for item in app.expander)
    _navigate(app, "Analytics")
    assert len(app.dataframe) == 1
    assert any(item.label == "Export execution metrics CSV" for item in app.get("download_button"))
    _navigate(app, "AI Playground")
    assert any(item.value == "72" for item in app.markdown)
    provider.generate.assert_called_once()
    files = list(dashboard.METRICS_DIRECTORY.glob("*.json"))
    assert len(files) == 1
    assert "Calculate" not in files[0].read_text(encoding="utf-8")


def test_retrieval_and_escalation_traces(interface):
    app, provider, _ = interface
    _navigate(app, "AI Playground")
    _click(app, "Handbook")
    _click(app, "Run Inference")
    assert any("employee-handbook.md#3" in item.label for item in app.expander)
    _click(app, "Escalation")
    assert app.slider(key="threshold").value == 0.90
    _click(app, "Run Inference")
    assert provider.generate.call_count == 3
    assert any("uncertain" in item.value for item in app.warning)
    _navigate(app, "Execution Graph")
    assert any("Advanced model · Executed" in item.label for item in app.expander)
    assert any("confidence below 0.90" in item.value for item in app.text)


def test_provider_failure_renders_sanitized_trace(interface):
    app, provider, _ = interface
    provider.generate.side_effect = ProviderError("quota_exhausted", "private exception text", model_id="test-fast")
    _navigate(app, "AI Playground")
    _click(app, "Factual")
    _click(app, "Run Inference")
    assert any("quota_exhausted" in item.value for item in app.error)
    assert all("private exception text" not in item.value for item in app.error)
    _navigate(app, "Execution Graph")
    assert any("Fast model · Failed" in item.label for item in app.expander)


def test_history_keeps_missing_values_distinct_from_zero(tmp_path):
    missing = ExecutionEngine(Mock(generate=Mock(side_effect=_inference)), metrics_directory=tmp_path).run(
        "A short prompt",
    )
    explicit_zero = missing.metrics.model_copy(update={
        "reported_usage": TokenUsage(prompt_tokens=0, output_tokens=0, total_tokens=0),
        "estimated_cost_usd": 0.0,
    })
    records, errors = dashboard.load_history(tmp_path, [missing])
    assert len(records) == 1 and errors == 0
    frame = dashboard.history_frame([records[0], explicit_zero])
    assert pd.isna(frame.loc[0, "Reported tokens"])
    assert pd.isna(frame.loc[0, "Estimated USD"])
    assert frame.loc[1, "Reported tokens"] == 0
    assert frame.loc[1, "Estimated USD"] == 0
    assert dashboard.optional_sum([None]) is None
    assert dashboard.optional_sum([None, 0]) == 0


def test_graph_uses_plan_ids_and_actual_trace():
    result = ExecutionEngine(Mock(generate=Mock(side_effect=_inference))).run("Compare rail and road freight.")
    graph = dashboard.execution_dot(result)
    assert "test-fast" in graph
    assert "test-advanced" not in graph
    assert "Skipped" in graph and "style=dashed" in graph and "confidence < 0.70" in graph
    assert "node_1 -> final" in graph and "node_2 -> final" not in graph


def test_benchmark_reads_results_when_available(interface):
    app, _, _ = interface
    dashboard.BENCHMARK_PATH.write_text(
        "prompt_id,mode,latency_ms,model_calls\nexample,fixed,220,1\nexample,adaptive,115,1\n",
        encoding="utf-8",
    )
    _navigate(app, "Benchmark")
    assert len(app.dataframe[0].value) == 2


def test_benchmark_renders_run_summary_and_side_by_side_review(interface):
    from benchmarks.runner import BenchmarkConfig, BenchmarkStore, dataset_fingerprint, run_benchmark

    app, provider, _ = interface
    store = BenchmarkStore(dashboard.BENCHMARK_PATH)
    run_benchmark(provider, BenchmarkConfig(
        model_ids={"fast": "test-fast", "advanced": "test-advanced", "verifier": "test-verifier"},
        dataset_fingerprint=dataset_fingerprint(), pace_seconds=0,
    ), ("arithmetic",), store=store)
    _navigate(app, "Benchmark")
    assert any("1/1 completed prompt pairs" in status.value for status in app.success)
    assert sum(item.value == "72" for item in app.markdown) == 2
    assert any("Download benchmark CSV" == item.label for item in app.get("download_button"))


def test_read_only_mode_disables_live_playground_and_benchmark(interface, monkeypatch):
    app, _, factory = interface
    monkeypatch.setenv("NEUROROUTE_ENABLE_LIVE", "false")
    _navigate(app, "AI Playground")
    assert next(button for button in app.button if button.label == "Run Inference").disabled
    assert any("Live inference is disabled" in item.value for item in app.info)
    _navigate(app, "Benchmark")
    assert next(button for button in app.button if button.label == "Quick Benchmark").disabled
    factory.assert_not_called()


def test_no_key_can_view_published_benchmark(monkeypatch, tmp_path):
    import benchmark_view

    missing_results = tmp_path / "benchmark" / "results.csv"
    monkeypatch.setattr(dashboard, "BENCHMARK_PATH", missing_results)
    monkeypatch.setattr(benchmark_view, "BENCHMARK_PATH", missing_results)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("NEUROROUTE_ENABLE_LIVE", raising=False)
    monkeypatch.setattr("core.providers.load_dotenv", lambda *_: None)
    factory = Mock()
    monkeypatch.setattr("core.providers.GeminiProvider", factory)
    app = AppTest.from_file(str(APP_PATH), default_timeout=20).run()
    _navigate(app, "AI Playground")
    assert next(button for button in app.button if button.label == "Run Inference").disabled
    assert any("GEMINI_API_KEY" in item.value for item in app.warning)
    _navigate(app, "Benchmark")
    assert any("12/12 completed prompt pairs" in item.value for item in app.success)
    assert any("Download benchmark CSV" == item.label for item in app.get("download_button"))
    factory.assert_not_called()


def test_nested_streamlit_settings_use_secret_fallback(monkeypatch):
    from collections import ChainMap
    import app

    monkeypatch.setattr(app.st, "secrets", {"neuroroute": ChainMap({
        "GEMINI_API_KEY": "private-test-value",
        "GEMINI_FAST_MODEL": "example-fast-model",
        "NEUROROUTE_ENABLE_LIVE": False,
    })})
    monkeypatch.setattr("core.providers.load_dotenv", lambda *_: None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_FAST_MODEL", raising=False)
    monkeypatch.delenv("NEUROROUTE_ENABLE_LIVE", raising=False)
    settings, enabled = app._dashboard_configuration()
    assert settings.fast_model == "example-fast-model"
    assert settings.api_key == SecretStr("private-test-value")
    assert not enabled
