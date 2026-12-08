from collections import Counter
from unittest.mock import Mock

import pytest

from benchmarks.analysis import summarize
from benchmarks.dataset import CASES, DATASET, QUICK_IDS, evaluate
from benchmarks.runner import BenchmarkConfig, BenchmarkError, BenchmarkStore, dataset_fingerprint, run_benchmark
from core.providers import InferenceResult, ProviderError, TokenUsage
from tools.retrieval import DEFAULT_KNOWLEDGE_BASE


def settings(**overrides):
    return BenchmarkConfig(
        model_ids={"fast": "fast-test", "advanced": "advanced-test", "verifier": "verifier-test"},
        dataset_fingerprint=dataset_fingerprint(), pace_seconds=0, **overrides,
    )


def provider_for(answer="Tokyo", usage=True):
    def generate(role, prompt, *, config=None):
        tokens = TokenUsage(prompt_tokens=5, output_tokens=5, total_tokens=10) if usage else None
        return InferenceResult(role=role, model_id=f"{role}-test", text=answer, latency_ms=2, usage=tokens)

    return Mock(generate=Mock(side_effect=generate))


def test_dataset_and_real_document_references():
    assert len(DATASET) == len(CASES) == 12
    assert Counter(case.category for case in DATASET) == {
        "simple": 3, "medium": 3, "complex": 2, "mathematical": 2, "retrieval": 2,
    }
    assert len(set(QUICK_IDS)) == 5 and set(QUICK_IDS) <= CASES.keys()
    for case in DATASET:
        if case.evidence:
            source = case.evidence.split("#")[0]
            assert case.expected_answer in (DEFAULT_KNOWLEDGE_BASE / source).read_text(encoding="utf-8")


@pytest.mark.parametrize(("key", "answer", "grade", "cited"), [
    ("capital", "**TOKYO**.", "pass", None),
    ("capital", "Kyoto, not Tokyo.", "fail", None),
    ("distance", "2.5 km is **2,500 meters**.", "pass", None),
    ("arithmetic", "(18 + 6) × 3 = 71", "fail", None),
    ("leave", "Full-time employees receive 18 days [employee-handbook.md#3].", "pass", True),
    ("reimbursement", "Submit within 60 calendar days.", "fail", False),
    ("leave", "I don't have access to the handbook.", "indeterminate", False),
    ("freight", "A detailed answer.", "indeterminate", None),
])
def test_quality_checks(key, answer, grade, cited):
    assert evaluate(CASES[key], answer) == (grade, cited)


def test_fixed_and_adaptive_share_original_prompt_and_persist(tmp_path):
    provider = provider_for(answer="72")
    store = BenchmarkStore(tmp_path / "results.csv")
    persisted = []
    run = run_benchmark(provider, settings(), ("arithmetic",), store=store,
                        progress=lambda *_: persisted.append(len(store.read_attempts())))
    attempts = store.read_attempts()
    assert persisted == [1, 2]
    fixed = next(row for row in attempts if row.mode == "fixed")
    adaptive = next(row for row in attempts if row.mode == "adaptive")
    calls = provider.generate.call_args_list
    assert any(call.args == ("advanced", CASES["arithmetic"].prompt) for call in calls)
    assert any(call.args[0] == "fast" and CASES["arithmetic"].prompt in call.args[1] and "72" in call.args[1]
               for call in calls)
    assert not fixed.tools and fixed.model_calls == 1
    assert adaptive.tools == ("CALCULATOR",) and adaptive.path == ("CALCULATOR", "FAST_MODEL")
    assert fixed.correctness == adaptive.correctness == "pass"
    assert store.read_run(run.run_id) == run
    summary = summarize(run, attempts)
    assert summary.complete and summary.completed_prompt_pairs == 1
    assert summary.tokens.reduction_percent == 0
    assert summary.cost.reduction_percent is None


def test_resume_expands_and_does_not_repeat_completed_calls(tmp_path):
    provider = provider_for()
    store = BenchmarkStore(tmp_path / "results.csv")
    config = settings()
    run = run_benchmark(provider, config, ["capital"], store=store)
    resumed = run_benchmark(provider, config, ["capital", "distance"], store=store, resume=run.run_id)
    assert resumed.run_id == run.run_id
    assert provider.generate.call_count == 4
    assert len(store.read_attempts()) == 4
    changed = config.model_copy(update={"model_ids": {"advanced": "different"}})
    with pytest.raises(BenchmarkError, match="differ"):
        run_benchmark(provider, changed, ["capital"], store=store, resume=run.run_id)
    assert provider.generate.call_count == 4


def test_quota_failure_is_persisted_and_stops_run(tmp_path):
    provider = provider_for()
    provider.generate.side_effect = ProviderError("quota_exhausted", "secret raw message", model_id="advanced-test")
    store = BenchmarkStore(tmp_path / "results.csv")
    run = run_benchmark(provider, settings(), ["capital", "distance"], store=store)
    rows = store.read_attempts()
    summary = summarize(run, rows)
    assert not summary.complete and summary.completed_prompt_pairs == 0
    assert summary.pipeline["fixed"].failed == 1
    assert summary.pipeline["fixed"].model_calls == 1
    assert rows[0].reported_total_tokens is None
    assert "quota_exhausted" in run.stopped_reason and provider.generate.call_count == 1
    assert "secret raw message" not in store.path.read_text(encoding="utf-8")


def test_retried_attempts_are_counted_and_missing_usage_excludes_pair(tmp_path, monkeypatch):
    monkeypatch.setattr("benchmarks.runner.sleep", lambda _: None)
    provider = provider_for()
    generate = provider.generate.side_effect
    provider.generate.side_effect = [
        ProviderError("api_error", "service unavailable", status_code=503, model_id="advanced-test"),
        generate("advanced", ""), generate("fast", ""),
    ]
    store = BenchmarkStore(tmp_path / "results.csv")
    run = run_benchmark(provider, settings(), ["capital"], store=store)
    summary = summarize(run, store.read_attempts())
    assert summary.complete and summary.latency.pairs == 1
    assert summary.pipeline["fixed"].model_calls == 2
    assert summary.pipeline["fixed"].failed_attempts == 1
    assert summary.pipeline["fixed"].reported_tokens == 10
    assert summary.tokens.pairs == 0 and summary.tokens.reduction_percent is None


def test_missing_tokens_across_entire_successful_run_stay_unavailable(tmp_path):
    store = BenchmarkStore(tmp_path / "results.csv")
    run = run_benchmark(provider_for(usage=False), settings(), ["capital"], store=store)
    summary = summarize(run, store.read_attempts())
    assert summary.complete and summary.latency.pairs == 1
    assert summary.pipeline["adaptive"].reported_tokens is None
    assert summary.pipeline["adaptive"].estimated_cost_usd is None
    assert summary.tokens.reduction_percent is None
