"""Request and public response contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from benchmarks.analysis import BenchmarkSummary
from benchmarks.runner import BenchmarkAttempt
from core.complexity import ComplexityAssessment
from core.planner import POLICIES, ExecutionLimits, ExecutionPlan, PolicyName, RoutingPolicy


class InferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
    confidence_threshold: float | None = Field(default=None, ge=0, le=1)
    policy: PolicyName = PolicyName.BALANCED

    def effective_policy(self) -> RoutingPolicy:
        policy = POLICIES[self.policy]
        if self.confidence_threshold is None:
            return policy
        limits = ExecutionLimits.model_validate({
            **policy.limits.model_dump(), "confidence_threshold": self.confidence_threshold,
        })
        return policy.model_copy(update={"limits": limits})


class SystemStatus(BaseModel):
    status: Literal["ok"] = "ok"
    credentials_configured: bool
    live_enabled: bool
    models: dict[str, str | None]


class RoutePreview(BaseModel):
    prompt: str
    assessment: ComplexityAssessment
    plan: ExecutionPlan
    alternatives: list[ExecutionPlan]


class ReplayExample(BaseModel):
    title: str
    prompt: str
    attempt: BenchmarkAttempt


class ReplayCatalog(BaseModel):
    run_id: str
    detail: Literal["attempt_order_only"] = "attempt_order_only"
    examples: list[ReplayExample]


class PublishedBenchmark(BaseModel):
    run_id: str
    model_ids: dict[str, str]
    summary: BenchmarkSummary
    attempts: list[BenchmarkAttempt]
    prompts: dict[str, str]
    stable_checkpoint: str = "090bf54"
    stable_tests_passed: int = 113
