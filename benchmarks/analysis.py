"""Aggregate recorded outcomes and compare like-for-like prompt pairs."""

from collections.abc import Iterable
from statistics import mean, median

from pydantic import BaseModel

from benchmarks.runner import MODES, BenchmarkAttempt, BenchmarkRun


class Outcome(BaseModel):
    latest: BenchmarkAttempt
    attempts: int
    failed_attempts: int
    latency_ms: float
    model_calls: int
    successful_model_calls: int
    reported_tokens: int | None
    calls_with_total_tokens: int
    estimated_cost_usd: float | None
    tools: int
    escalations: int


def _sum_known(values: Iterable[int | float | None]) -> int | float | None:
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _sum_complete(values: Iterable[float | None]) -> float | None:
    items = list(values)
    return sum(item for item in items if item is not None) if items and None not in items else None


def outcomes_for(run: BenchmarkRun, attempts: Iterable[BenchmarkAttempt]) -> list[Outcome]:
    groups: dict[tuple[str, str], list[BenchmarkAttempt]] = {}
    for row in attempts:
        if row.run_id == run.run_id and row.prompt_id in run.prompt_ids:
            groups.setdefault((row.prompt_id, row.mode), []).append(row)
    outcomes = []
    for rows in groups.values():
        latest = max(rows, key=lambda row: row.attempt)
        outcomes.append(Outcome(
            latest=latest, attempts=len(rows), failed_attempts=sum(not row.completed for row in rows),
            latency_ms=sum(row.latency_ms for row in rows), model_calls=sum(row.model_calls for row in rows),
            successful_model_calls=sum(row.successful_model_calls for row in rows),
            reported_tokens=_sum_known(row.reported_total_tokens for row in rows),
            calls_with_total_tokens=sum(row.calls_with_total_tokens for row in rows),
            estimated_cost_usd=_sum_complete(row.estimated_cost_usd for row in rows),
            tools=sum(len(row.tools) for row in rows), escalations=sum(row.escalations for row in rows),
        ))
    return outcomes


class PipelineSummary(BaseModel):
    recorded: int
    completed: int
    successful: int
    failed: int
    partial: int
    attempts: int
    failed_attempts: int
    failure_rate: float | None
    average_latency_ms: float | None
    median_latency_ms: float | None
    reported_tokens: int | None
    average_reported_tokens: float | None
    executions_with_token_totals: int
    calls_with_total_tokens: int
    model_calls: int
    successful_model_calls: int
    average_model_calls: float | None
    tools: int
    escalations: int
    escalation_rate: float | None
    estimated_cost_usd: float | None
    objective_passed: int
    objective_evaluated: int
    objective_rate: float | None


def pipeline_summary(items: list[Outcome]) -> PipelineSummary:
    count = len(items)
    complete = sum(item.latest.completed for item in items)
    success = sum(item.latest.success for item in items)
    grades = [item.latest.correctness for item in items if item.latest.correctness != "indeterminate"]
    passed = grades.count("pass")
    tokens = [item.reported_tokens for item in items if item.reported_tokens is not None]
    return PipelineSummary(
        recorded=count, completed=complete, successful=success, failed=count - success, partial=success - complete,
        attempts=sum(item.attempts for item in items), failed_attempts=sum(item.failed_attempts for item in items),
        failure_rate=(count - success) / count if count else None,
        average_latency_ms=mean(item.latency_ms for item in items) if count else None,
        median_latency_ms=median(item.latency_ms for item in items) if count else None,
        reported_tokens=sum(tokens) if tokens else None, average_reported_tokens=mean(tokens) if tokens else None,
        executions_with_token_totals=len(tokens), calls_with_total_tokens=sum(item.calls_with_total_tokens for item in items),
        model_calls=sum(item.model_calls for item in items),
        successful_model_calls=sum(item.successful_model_calls for item in items),
        average_model_calls=mean(item.model_calls for item in items) if count else None,
        tools=sum(item.tools for item in items), escalations=sum(item.escalations for item in items),
        escalation_rate=sum(item.escalations > 0 for item in items) / count if count else None,
        estimated_cost_usd=_sum_complete(item.estimated_cost_usd for item in items),
        objective_passed=passed, objective_evaluated=len(grades), objective_rate=passed / len(grades) if grades else None,
    )


class MetricComparison(BaseModel):
    pairs: int
    fixed: float | None
    adaptive: float | None
    reduction_percent: float | None


def _compare(pairs: Iterable[tuple[int | float | None, int | float | None]]) -> MetricComparison:
    comparable = [(fixed, adaptive) for fixed, adaptive in pairs if fixed is not None and adaptive is not None]
    if not comparable:
        return MetricComparison(pairs=0, fixed=None, adaptive=None, reduction_percent=None)
    fixed = sum(pair[0] for pair in comparable)
    adaptive = sum(pair[1] for pair in comparable)
    return MetricComparison(pairs=len(comparable), fixed=fixed, adaptive=adaptive,
                            reduction_percent=100 * (fixed - adaptive) / fixed if fixed else None)


class BenchmarkSummary(BaseModel):
    planned_prompt_pairs: int
    completed_prompt_pairs: int
    complete: bool
    stopped_reason: str | None
    pipeline: dict[str, PipelineSummary]
    retrieval: dict[str, PipelineSummary]
    non_retrieval: dict[str, PipelineSummary]
    latency: MetricComparison
    tokens: MetricComparison
    cost: MetricComparison


def summarize(run: BenchmarkRun, attempts: Iterable[BenchmarkAttempt]) -> BenchmarkSummary:
    outcomes = outcomes_for(run, attempts)
    by_key = {(item.latest.prompt_id, item.latest.mode): item for item in outcomes if item.latest.completed}
    pairs = [(by_key[(key, "fixed")], by_key[(key, "adaptive")]) for key in run.prompt_ids
             if (key, "fixed") in by_key and (key, "adaptive") in by_key]
    by_mode = {mode: [item for item in outcomes if item.latest.mode == mode] for mode in MODES}
    return BenchmarkSummary(
        planned_prompt_pairs=len(run.prompt_ids), completed_prompt_pairs=len(pairs),
        complete=len(pairs) == len(run.prompt_ids), stopped_reason=run.stopped_reason,
        pipeline={mode: pipeline_summary(items) for mode, items in by_mode.items()},
        retrieval={mode: pipeline_summary([item for item in items if item.latest.category == "retrieval"])
                   for mode, items in by_mode.items()},
        non_retrieval={mode: pipeline_summary([item for item in items if item.latest.category != "retrieval"])
                       for mode, items in by_mode.items()},
        latency=_compare((fixed.latency_ms, adaptive.latency_ms) for fixed, adaptive in pairs),
        tokens=_compare((fixed.reported_tokens, adaptive.reported_tokens) for fixed, adaptive in pairs
                        if fixed.calls_with_total_tokens == fixed.model_calls
                        and adaptive.calls_with_total_tokens == adaptive.model_calls),
        cost=_compare((fixed.estimated_cost_usd, adaptive.estimated_cost_usd) for fixed, adaptive in pairs),
    )
