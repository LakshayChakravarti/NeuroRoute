"""Execution telemetry and optional metadata-only JSON persistence."""

import os
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from core.complexity import ComplexityCategory
from core.evaluator import ConfidenceAssessment
from core.planner import NodeType
from core.providers import TokenUsage


class NodeTrace(BaseModel):
    node_id: str
    node_type: NodeType
    status: Literal["executed", "skipped", "failed"]
    reason: str
    started_at: datetime
    completed_at: datetime
    latency_ms: float = Field(ge=0)
    model_id: str | None = None
    model_completed: bool = False
    usage: TokenUsage | None = None
    output: str | None = None
    error: str | None = None
    provider_status_code: int | None = None


class ModelPricing(BaseModel):
    input_usd_per_million: float = Field(ge=0, allow_inf_nan=False)
    output_usd_per_million: float = Field(ge=0, allow_inf_nan=False)
    cached_input_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ExecutionMetrics(BaseModel):
    run_id: UUID
    total_latency_ms: float
    node_latency_ms: dict[str, float]
    attempted_model_calls: int
    successful_model_calls: int
    model_ids: tuple[str, ...]
    reported_usage: TokenUsage | None
    calls_with_usage: int
    tool_invocations: tuple[NodeType, ...]
    escalation_count: int
    selected_path: tuple[NodeType, ...]
    node_statuses: dict[str, Literal["executed", "skipped", "failed"]]
    confidence_score: float | None
    confidence_method: Literal["heuristic", "verifier_model"] | None
    success: bool
    estimated_cost_usd: float | None
    complexity_category: ComplexityCategory | None = None
    recorded_at: datetime | None = None


def _estimate(trace: NodeTrace, pricing: Mapping[str, ModelPricing]) -> float | None:
    rate = pricing.get(trace.model_id or "")
    usage = trace.usage
    if rate is None or usage is None or usage.prompt_tokens is None or usage.output_tokens is None:
        return None
    cached = usage.cached_tokens or 0
    cached_rate = rate.cached_input_usd_per_million
    if cached_rate is None:
        cached_rate = rate.input_usd_per_million
    return (
        (usage.prompt_tokens - cached) * rate.input_usd_per_million
        + cached * cached_rate
        + (usage.output_tokens + (usage.thought_tokens or 0)) * rate.output_usd_per_million
    ) / 1_000_000


def collect_metrics(
    run_id: UUID,
    latency_ms: float,
    traces: Sequence[NodeTrace],
    escalations: int,
    confidence: ConfidenceAssessment | None,
    success: bool,
    pricing: Mapping[str, ModelPricing],
    *,
    complexity_category: ComplexityCategory | None = None,
) -> ExecutionMetrics:
    attempted = [trace for trace in traces if trace.status != "skipped"]
    models = [trace for trace in attempted if trace.node_type.model_role is not None]
    usage = [trace.usage for trace in models if trace.usage is not None]
    totals = {}
    for field in TokenUsage.model_fields:
        counts = [count for item in usage if (count := getattr(item, field)) is not None]
        totals[field] = sum(counts) if counts else None
    costs = [_estimate(trace, pricing) for trace in models]
    return ExecutionMetrics(
        run_id=run_id, total_latency_ms=latency_ms,
        node_latency_ms={trace.node_id: trace.latency_ms for trace in traces},
        attempted_model_calls=len(models), successful_model_calls=sum(trace.model_completed for trace in models),
        model_ids=tuple(trace.model_id for trace in models if trace.model_id is not None),
        reported_usage=TokenUsage(**totals) if usage else None, calls_with_usage=len(usage),
        tool_invocations=tuple(trace.node_type for trace in attempted if trace.node_type.model_role is None),
        escalation_count=escalations, selected_path=tuple(trace.node_type for trace in attempted),
        node_statuses={trace.node_id: trace.status for trace in traces},
        confidence_score=confidence.score if confidence is not None else None,
        confidence_method=confidence.method if confidence is not None else None,
        success=success,
        estimated_cost_usd=sum(cost for cost in costs if cost is not None)
        if costs and all(cost is not None for cost in costs) else None,
        complexity_category=complexity_category, recorded_at=datetime.now(UTC),
    )


def persist_metrics(metrics: ExecutionMetrics, directory: Path) -> Path:
    """Write one atomic JSON record per run, omitting prompts, answers, and config."""
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"{metrics.run_id}.json"
    with NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".tmp", dir=directory, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(metrics.model_dump_json(indent=2))
            handle.close()
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)
    return destination
