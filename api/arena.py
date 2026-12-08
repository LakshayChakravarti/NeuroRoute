"""Run direct and adaptive inference once each for an interactive comparison."""

from collections.abc import Callable
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from api.schemas import InferenceRequest
from benchmarks.dataset import DATASET, Grade, evaluate
from benchmarks.runner import run_fixed
from core.executor import ExecutionEngine, ExecutionResult
from core.metrics import ExecutionMetrics


class ArenaSide(BaseModel):
    answer: str | None
    metrics: ExecutionMetrics
    errors: tuple[str, ...] = ()
    grade: Grade | None = None


class ArenaDifferences(BaseModel):
    latency_percent: float | None
    reported_tokens_percent: float | None
    model_calls: int
    tool_invocations: int


class ArenaResult(BaseModel):
    prompt: str
    fixed: ArenaSide
    adaptive: ArenaSide
    execution: ExecutionResult
    differences: ArenaDifferences | None


def _relative(fixed: int | float | None, adaptive: int | float | None) -> float | None:
    if fixed is None or adaptive is None or fixed <= 0:
        return None
    return 100 * (adaptive - fixed) / fixed


def compare(
    request: InferenceRequest, engine: ExecutionEngine, *,
    notify: Callable[[str, dict], None], execution_id: UUID,
) -> ArenaResult:
    case = next((case for case in DATASET if case.prompt == request.prompt and case.check), None)
    notify("pipeline_started", {"pipeline": "fixed"})
    answer, metrics, errors = run_fixed(engine.provider, request.prompt, engine.pricing)
    fixed = ArenaSide(answer=answer, metrics=metrics, errors=errors, grade=evaluate(case, answer)[0] if case else None)
    notify("pipeline_finished", {"pipeline": "fixed", "side": fixed})
    notify("pipeline_started", {"pipeline": "adaptive"})
    def relay(event):
        if event.type not in {"execution_started", "execution_completed", "execution_failed"}:
            notify(event.type, event.data)

    execution = engine.run(request.prompt, policy=request.effective_policy(), run_id=execution_id, on_event=relay)
    provider_codes = [trace.provider_status_code for trace in execution.traces if trace.provider_status_code is not None]
    errors = tuple(execution.errors) + tuple(f"Gemini returned HTTP {code}." for code in provider_codes)
    adaptive = ArenaSide(
        answer=execution.final_response, metrics=execution.metrics, errors=errors,
        grade=evaluate(case, execution.final_response)[0] if case else None,
    )
    notify("pipeline_finished", {"pipeline": "adaptive", "side": adaptive})
    differences = None
    if fixed.metrics.success and adaptive.metrics.success and not (fixed.errors or adaptive.errors):
        fixed_usage = fixed.metrics.reported_usage
        adaptive_usage = adaptive.metrics.reported_usage
        models = [trace for trace in execution.traces if trace.node_type.model_role and trace.status != "skipped"]
        covered = len(models) == adaptive.metrics.attempted_model_calls and all(
            trace.usage is not None and trace.usage.total_tokens is not None for trace in models
        )
        differences = ArenaDifferences(
            latency_percent=_relative(fixed.metrics.total_latency_ms, adaptive.metrics.total_latency_ms),
            reported_tokens_percent=_relative(
                fixed_usage.total_tokens if fixed_usage else None,
                adaptive_usage.total_tokens if adaptive_usage and covered else None,
            ),
            model_calls=adaptive.metrics.attempted_model_calls - fixed.metrics.attempted_model_calls,
            tool_invocations=len(adaptive.metrics.tool_invocations) - len(fixed.metrics.tool_invocations),
        )
    return ArenaResult(prompt=request.prompt, fixed=fixed, adaptive=adaptive, execution=execution,
                       differences=differences)
