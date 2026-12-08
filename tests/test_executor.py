import json

import pytest

from core.complexity import assess_complexity
from core.executor import ExecutionEngine
from core.metrics import ExecutionMetrics, ModelPricing
from core.planner import ExecutionLimits, ExecutionPlan, NodeType, build_plan
from core.providers import InferenceResult, ProviderError, TokenUsage


MEDIUM = "Compare rail and road freight for a small warehouse."
COMPLEX = (
    "Compare three migration scenarios, justify a recommendation, and evaluate edge cases. "
    "First estimate downtime for each case, then use the result to rank the options. "
    "The output must include a table and stay under 400 words."
)
GOOD_COMPARISON = "Rail freight handles predictable volumes. Road freight offers flexibility for a small warehouse."
USAGE = TokenUsage(prompt_tokens=100, output_tokens=25, cached_tokens=20, thought_tokens=5, total_tokens=130)


class StubProvider:
    def __init__(self, *outputs, usage=USAGE, same_model=False):
        self.outputs = iter(outputs)
        self.calls = []
        self.usage = usage
        self.same_model = same_model

    def generate(self, role, prompt, *, config=None):
        self.calls.append((role, prompt, config))
        output = next(self.outputs)
        if isinstance(output, Exception):
            raise output
        return InferenceResult(
            role=role, model_id="shared" if self.same_model else f"model-{role}", text=output,
            usage=self.usage, latency_ms=1,
        )


def test_calculator_executes_before_model():
    provider = StubProvider("72")
    prompt = "Calculate (18 + 6) * 3."
    assessment = assess_complexity(prompt)
    plan = build_plan(assessment)
    result = ExecutionEngine(provider).execute(prompt, assessment, plan)
    assert result.plan == plan
    assert result.calculations == {"(18 + 6) * 3": "72"}
    assert '"(18 + 6) * 3": "72"' in provider.calls[0][1]
    assert result.metrics.selected_path == (NodeType.CALCULATOR, NodeType.FAST_MODEL)
    assert result.metrics.tool_invocations == (NodeType.CALCULATOR,)
    assert all(trace.status == "executed" and trace.completed_at >= trace.started_at for trace in result.traces)
    assert result.confidence.method == "heuristic"
    assert not result.confidence.recommend_escalation


def test_custom_validated_plan_controls_model_dispatch():
    prompt = "What is the capital of Japan?"
    assessment = assess_complexity(prompt)
    data = build_plan(assessment).model_dump(mode="json")
    data["nodes"][0]["type"] = "ADVANCED_MODEL"
    plan = ExecutionPlan.model_validate(data)
    provider = StubProvider("Tokyo")
    result = ExecutionEngine(provider).execute(prompt, assessment, plan)
    assert provider.calls[0][0] == "advanced"
    assert result.metrics.selected_path == (NodeType.ADVANCED_MODEL,)


def test_calculation_disagreement_warns():
    result = ExecutionEngine(StubProvider("The result is 73.")).run("Calculate (18 + 6) * 3.")
    assert result.confidence.recommend_escalation
    assert "calculator" in result.confidence.issues[0]
    assert any("uncertain" in warning for warning in result.warnings)


def test_symbolic_math_reports_extraction_limitation():
    result = ExecutionEngine(StubProvider("x is 3.")).run("Solve for x: x + 5 = 8.")
    assert not result.metrics.tool_invocations
    assert any("No supported numeric expression" in warning for warning in result.warnings)


def test_retrieved_context_is_passed_to_model():
    provider = StubProvider("Employees receive 18 days of paid annual leave [employee-handbook.md#3].")
    result = ExecutionEngine(provider).run("According to the employee handbook, what is the annual leave allowance?")
    assert result.retrieved_chunks[0].source == "employee-handbook.md"
    assert "18 days" in provider.calls[0][1]
    assert "Cite relevant chunk IDs" in provider.calls[0][1]
    assert not result.confidence.issues


def test_missing_retrieval_fails_and_blocks_dependents(tmp_path):
    provider = StubProvider()
    result = ExecutionEngine(provider, knowledge_base=tmp_path).run(
        "According to the employee handbook, what is the annual leave allowance?"
    )
    assert [trace.status for trace in result.traces] == ["failed", "skipped"]
    assert "Unsuccessful dependencies" in result.traces[-1].reason
    assert result.final_response is None
    assert not result.metrics.success
    assert not provider.calls


def test_verifier_uses_structured_provider_call():
    provider = StubProvider("A migration plan.", '{"score":0.83,"explanation":"Adequate.","issues":[]}')
    result = ExecutionEngine(provider).run(COMPLEX)
    assert result.metrics.selected_path == (NodeType.ADVANCED_MODEL, NodeType.VERIFIER)
    _, verifier_prompt, config = provider.calls[1]
    assert "A migration plan." in verifier_prompt
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema["required"] == ["score", "explanation", "issues"]
    assert result.confidence.method == "verifier_model"
    assert result.confidence.score == 0.83
    assert result.metrics.attempted_model_calls == 2


@pytest.mark.parametrize("invalid", ["not JSON", '{"score":5,"explanation":"Too high","issues":[]}'])
def test_malformed_verifier_keeps_heuristic_and_blocks_verifier_based_escalation(invalid):
    provider = StubProvider(GOOD_COMPARISON, invalid)
    result = ExecutionEngine(provider).run(f"{MEDIUM} Verify the result.")
    assert [trace.status for trace in result.traces] == ["executed", "failed", "skipped"]
    assert "confidence schema" in result.traces[1].error
    assert result.final_response == GOOD_COMPARISON
    assert result.confidence.method == "heuristic"
    assert result.metrics.attempted_model_calls == 2
    assert result.traces[1].usage == USAGE


def test_escalation_records_context_cost_and_same_model_refinement():
    provider = StubProvider("I don't know.", GOOD_COMPARISON, same_model=True)
    result = ExecutionEngine(provider).run(MEDIUM)
    assert [call[0] for call in provider.calls] == ["fast", "advanced"]
    escalation = result.escalations[0]
    assert escalation.original_model_id == escalation.escalation_model_id == "shared"
    assert "second-pass refinement" in escalation.reason
    assert escalation.confidence_before.score < 0.7 <= escalation.confidence_after.score
    assert escalation.latency_ms >= 0
    assert escalation.usage == USAGE
    assert "I don't know." in provider.calls[-1][1]
    assert "insufficient information" in provider.calls[-1][1]
    assert result.metrics.escalation_count == 1
    assert result.final_response == GOOD_COMPARISON


def test_high_confidence_skips_conditional_node():
    result = ExecutionEngine(StubProvider(GOOD_COMPARISON)).run(MEDIUM)
    assert [trace.status for trace in result.traces] == ["executed", "skipped"]
    assert result.metrics.escalation_count == 0
    assert "threshold" in result.traces[-1].reason


def test_verifier_confidence_triggers_third_and_last_model_call():
    provider = StubProvider(
        GOOD_COMPARISON,
        '{"score":0.45,"explanation":"Omitted specifics.","issues":["Include costs."]}',
        GOOD_COMPARISON + " Address route costs case by case.",
    )
    result = ExecutionEngine(provider).run(f"{MEDIUM} Verify the result.")
    assert [call[0] for call in provider.calls] == ["fast", "verifier", "advanced"]
    assert result.metrics.attempted_model_calls == 3
    assert result.escalations[0].confidence_before.method == "verifier_model"
    assert "Include costs." in provider.calls[-1][1]


@pytest.mark.parametrize("limits", [ExecutionLimits(max_model_calls=1), ExecutionLimits(max_escalations=0)])
def test_limits_prevent_additional_calls_and_keep_low_confidence_warning(limits):
    result = ExecutionEngine(StubProvider("I don't know.")).run(MEDIUM, limits)
    assert result.metrics.attempted_model_calls == 1
    assert not result.escalations
    assert any("uncertain" in warning for warning in result.warnings)


def test_keeps_better_available_answer_after_worse_revision():
    result = ExecutionEngine(StubProvider("Rail only.", "I don't know.")).run(MEDIUM)
    assert result.final_response == "Rail only."
    assert not result.escalations[0].selected
    assert any("uncertain" in warning for warning in result.warnings)


def test_failed_escalation_keeps_original_and_records_attempt():
    provider = StubProvider("Rail only.", ProviderError("quota_exhausted", "unsafe detail", model_id="advanced"))
    result = ExecutionEngine(provider).run(MEDIUM)
    assert result.final_response == "Rail only."
    assert result.metrics.escalation_count == 1
    assert result.metrics.attempted_model_calls == 2
    assert result.metrics.successful_model_calls == 1
    assert result.escalations[0].confidence_after is None
    assert "unsafe detail" not in result.model_dump_json()


def test_provider_failure_is_sanitized_and_persisted(tmp_path):
    provider = StubProvider(ProviderError("timeout", "unsafe detail", model_id="model-fast"))
    result = ExecutionEngine(provider, metrics_directory=tmp_path).run("A private prompt")
    record = (tmp_path / f"{result.metrics.run_id}.json").read_text(encoding="utf-8")
    assert "A private prompt" not in record
    assert "unsafe detail" not in result.model_dump_json()
    assert result.traces[0].model_id == "model-fast"
    assert result.metrics.attempted_model_calls == 1
    assert result.metrics.successful_model_calls == 0
    assert result.metrics.reported_usage is None
    assert not json.loads(record)["success"]


def test_metrics_aggregate_usage_and_estimate_cost(tmp_path):
    prices = {name: ModelPricing(input_usd_per_million=2, output_usd_per_million=4,
                                 cached_input_usd_per_million=1)
              for name in ("model-fast", "model-advanced")}
    result = ExecutionEngine(StubProvider("Rail only.", GOOD_COMPARISON),
                             pricing=prices, metrics_directory=tmp_path).run(MEDIUM)
    metrics = result.metrics
    assert metrics.model_ids == ("model-fast", "model-advanced")
    assert metrics.reported_usage.total_tokens == 260
    assert metrics.reported_usage.thought_tokens == 10
    assert metrics.calls_with_usage == 2
    assert metrics.estimated_cost_usd == pytest.approx(0.0006)
    record = tmp_path / f"{metrics.run_id}.json"
    assert ExecutionMetrics.model_validate_json(record.read_text(encoding="utf-8")) == metrics
    assert GOOD_COMPARISON not in record.read_text(encoding="utf-8")


@pytest.mark.parametrize(("usage", "pricing"), [
    (USAGE, {}), (None, {"model-fast": ModelPricing(input_usd_per_million=1, output_usd_per_million=1)}),
    (TokenUsage(prompt_tokens=10), {"model-fast": ModelPricing(input_usd_per_million=1, output_usd_per_million=1)}),
])
def test_unknown_price_or_usage_leaves_cost_unavailable(usage, pricing):
    result = ExecutionEngine(StubProvider("Tokyo", usage=usage), pricing=pricing).run("Capital of Japan?")
    assert result.metrics.estimated_cost_usd is None
