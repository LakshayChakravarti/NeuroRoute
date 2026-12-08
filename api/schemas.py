"""Request and public response contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from benchmarks.analysis import BenchmarkSummary
from benchmarks.runner import BenchmarkAttempt


class InferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
    confidence_threshold: float = Field(default=0.7, ge=0, le=1)


class SystemStatus(BaseModel):
    status: Literal["ok"] = "ok"
    credentials_configured: bool
    live_enabled: bool
    models: dict[str, str | None]


class PublishedBenchmark(BaseModel):
    run_id: str
    model_ids: dict[str, str]
    summary: BenchmarkSummary
    attempts: list[BenchmarkAttempt]
    prompts: dict[str, str]
    stable_checkpoint: str = "090bf54"
    stable_tests_passed: int = 113
