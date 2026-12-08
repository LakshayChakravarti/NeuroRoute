"""Sequential, resumable fixed-versus-adaptive benchmark runner."""

import argparse
import csv
import hashlib
import json
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter, sleep
from typing import Literal
from uuid import UUID, uuid4

from google.genai import types
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from benchmarks.dataset import CASES, DATASET, QUICK_IDS, Category, Grade, PromptCase, evaluate
from core.executor import ExecutionEngine, ModelProvider
from core.metrics import ExecutionMetrics, ModelPricing, NodeTrace, collect_metrics
from core.planner import ExecutionLimits, NodeType
from core.providers import GeminiProvider, GeminiSettings, InferenceResult, ModelRole, ProviderError
from tools.retrieval import DEFAULT_KNOWLEDGE_BASE


BENCHMARK_PATH = Path(__file__).resolve().parents[1] / ".local" / "benchmark" / "results.csv"
Pipeline = Literal["fixed", "adaptive"]
MODES = ("fixed", "adaptive")
_STOP_ERRORS = {"quota_exhausted", "authentication", "configuration", "model_unavailable"}


class BenchmarkError(RuntimeError):
    pass


class BenchmarkConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    model_ids: dict[ModelRole, str]
    dataset_fingerprint: str
    protocol: Literal["v1"] = "v1"
    timeout_ms: int = 30_000
    limits: ExecutionLimits = Field(default_factory=ExecutionLimits)
    pricing: dict[str, ModelPricing] = Field(default_factory=dict)
    pace_seconds: float = Field(default=0.75, ge=0, le=60)
    max_retries: int = Field(default=1, ge=0, le=2)


class BenchmarkRun(BaseModel):
    run_id: UUID = Field(default_factory=uuid4)
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    config: BenchmarkConfig
    prompt_ids: tuple[str, ...]
    stopped_reason: str | None = None


class BenchmarkAttempt(BaseModel):
    run_id: UUID
    prompt_id: str
    category: Category
    mode: Pipeline
    attempt: int = Field(ge=1)
    timestamp: datetime
    answer: str | None
    success: bool
    latency_ms: float
    model_calls: int
    successful_model_calls: int
    model_ids: tuple[str, ...]
    model_versions: tuple[str, ...]
    input_tokens: int | None
    output_tokens: int | None
    thought_tokens: int | None
    cached_tokens: int | None
    reported_total_tokens: int | None
    calls_with_usage: int
    calls_with_total_tokens: int
    tools: tuple[NodeType, ...]
    escalations: int
    path: tuple[NodeType, ...]
    confidence: float | None
    confidence_method: Literal["heuristic", "verifier_model"] | None
    estimated_cost_usd: float | None
    correctness: Grade
    evidence_cited: bool | None
    errors: tuple[str, ...]

    @property
    def completed(self) -> bool:
        return self.success and not self.errors


_ARRAY_FIELDS = {"model_ids", "model_versions", "tools", "path", "errors"}


def csv_record(attempt: BenchmarkAttempt) -> dict:
    row = attempt.model_dump(mode="json")
    for field in _ARRAY_FIELDS:
        row[field] = json.dumps(row[field], ensure_ascii=False)
    return row


def _write_csv(handle, attempts: Sequence[BenchmarkAttempt]) -> None:
    writer = csv.DictWriter(handle, fieldnames=list(BenchmarkAttempt.model_fields))
    writer.writeheader()
    writer.writerows(csv_record(attempt) for attempt in attempts)


def export_csv(attempts: Sequence[BenchmarkAttempt]) -> str:
    """Keep spreadsheet formulas inert in downloaded or published answers."""
    handle = StringIO(newline="")
    safe = [
        row.model_copy(update={"answer": "'" + row.answer})
        if row.answer and row.answer.lstrip().startswith(("=", "+", "-", "@")) else row
        for row in attempts
    ]
    _write_csv(handle, safe)
    return handle.getvalue()


@contextmanager
def _atomic_file(path: Path) -> Iterator:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent,
                            suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            yield handle
            handle.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


class BenchmarkStore:
    def __init__(self, path: Path = BENCHMARK_PATH):
        self.path = path
        self.manifests = path.parent / "runs"

    @contextmanager
    def writer(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with (self.path.parent / ".writer.lock").open("a+b") as lock:
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise BenchmarkError("A benchmark is already running in this workspace.") from None
            else:
                import fcntl
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise BenchmarkError("A benchmark is already running in this workspace.") from None
            yield

    def read_attempts(self) -> list[BenchmarkAttempt]:
        try:
            with self.path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None:
                    return []
                if not set(BenchmarkAttempt.model_fields).issubset(reader.fieldnames):
                    raise BenchmarkError("The benchmark CSV uses an incompatible format.")
                return [BenchmarkAttempt.model_validate({
                    key: json.loads(value) if key in _ARRAY_FIELDS else value or None
                    for key, value in row.items()
                }) for row in reader]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, csv.Error):
            raise BenchmarkError("The benchmark CSV could not be read.") from None

    def write_attempts(self, attempts: Sequence[BenchmarkAttempt]) -> None:
        with _atomic_file(self.path) as handle:
            _write_csv(handle, attempts)

    def read_run(self, run_id: UUID) -> BenchmarkRun:
        try:
            return BenchmarkRun.model_validate_json((self.manifests / f"{run_id}.json").read_bytes())
        except (OSError, ValidationError):
            raise BenchmarkError("Benchmark run metadata is missing or invalid.") from None

    def runs(self) -> list[BenchmarkRun]:
        return sorted(
            (self.read_run(UUID(path.stem)) for path in self.manifests.glob("*.json")),
            key=lambda run: run.started_at, reverse=True,
        )

    def write_run(self, run: BenchmarkRun) -> None:
        with _atomic_file(self.manifests / f"{run.run_id}.json") as handle:
            handle.write(run.model_dump_json(indent=2))


def dataset_fingerprint(directory: Path = DEFAULT_KNOWLEDGE_BASE) -> str:
    checksum = hashlib.sha256()
    for case in DATASET:
        checksum.update(case.model_dump_json().encode())
    for path in sorted(directory.iterdir()):
        if path.is_file() and not path.is_symlink() and path.suffix.lower() in {".md", ".txt"}:
            checksum.update(path.name.encode())
            checksum.update(hashlib.sha256(path.read_bytes()).digest())
    return checksum.hexdigest()


class _ObservedProvider:
    def __init__(self, provider: ModelProvider):
        self.provider = provider
        self.errors: list[ProviderError] = []
        self.versions: list[str] = []

    def generate(
        self, role: ModelRole, prompt: str, *, config: types.GenerateContentConfig | None = None,
    ) -> InferenceResult:
        try:
            result = self.provider.generate(role, prompt, config=config)
        except ProviderError as exc:
            self.errors.append(exc)
            raise
        if result.model_version:
            self.versions.append(result.model_version)
        return result


def run_fixed(
    provider: ModelProvider, prompt: str, pricing: Mapping[str, ModelPricing],
) -> tuple[str | None, ExecutionMetrics, tuple[str, ...]]:
    started_at = datetime.now(UTC)
    start = perf_counter()
    answer, model_id, usage, error = None, None, None, None
    try:
        result = provider.generate("advanced", prompt)
        model_id, usage = result.model_id, result.usage
        answer = result.text if result.text.strip() else None
        if answer is None:
            error = "Gemini request failed (empty_response)."
    except ProviderError as exc:
        model_id, usage = exc.model_id, exc.usage
        known = _STOP_ERRORS | {"rate_limit", "timeout", "connection", "empty_response"}
        error = f"Gemini request failed ({exc.category if exc.category in known else 'api_error'})."
    elapsed = (perf_counter() - start) * 1000
    trace = NodeTrace(
        node_id="answer", node_type=NodeType.ADVANCED_MODEL, status="executed" if answer else "failed",
        reason="Fixed advanced-model baseline.", started_at=started_at, completed_at=datetime.now(UTC),
        latency_ms=elapsed, model_id=model_id, model_completed=answer is not None, usage=usage, error=error,
    )
    metrics = collect_metrics(uuid4(), elapsed, [trace], 0, None, answer is not None, pricing)
    return answer, metrics, (error,) if error else ()


def _execute(
    case: PromptCase, mode: Pipeline, number: int, run: BenchmarkRun, provider: ModelProvider,
) -> tuple[BenchmarkAttempt, list[ProviderError]]:
    observer = _ObservedProvider(provider)
    start = datetime.now(UTC)
    if mode == "fixed":
        answer, metrics, errors = run_fixed(observer, case.prompt, run.config.pricing)
        total_token_calls = int(metrics.reported_usage is not None and metrics.reported_usage.total_tokens is not None)
    else:
        result = ExecutionEngine(observer, pricing=run.config.pricing).run(case.prompt, run.config.limits)
        answer, metrics, errors = result.final_response, result.metrics, tuple(result.errors)
        total_token_calls = sum(trace.usage is not None and trace.usage.total_tokens is not None
                                for trace in result.traces)
    grade, cited = evaluate(case, answer)
    usage = metrics.reported_usage
    return BenchmarkAttempt(
        run_id=run.run_id, prompt_id=case.id, category=case.category, mode=mode, attempt=number,
        timestamp=start, answer=answer, success=metrics.success, latency_ms=metrics.total_latency_ms,
        model_calls=metrics.attempted_model_calls, successful_model_calls=metrics.successful_model_calls,
        model_ids=metrics.model_ids, model_versions=tuple(observer.versions),
        input_tokens=usage.prompt_tokens if usage else None, output_tokens=usage.output_tokens if usage else None,
        thought_tokens=usage.thought_tokens if usage else None, cached_tokens=usage.cached_tokens if usage else None,
        reported_total_tokens=usage.total_tokens if usage else None, calls_with_usage=metrics.calls_with_usage,
        calls_with_total_tokens=total_token_calls,
        tools=metrics.tool_invocations, escalations=metrics.escalation_count, path=metrics.selected_path,
        confidence=metrics.confidence_score, confidence_method=metrics.confidence_method,
        estimated_cost_usd=metrics.estimated_cost_usd, correctness=grade, evidence_cited=cited, errors=errors,
    ), observer.errors


def _transient(error: ProviderError) -> bool:
    return error.category in {"timeout", "connection", "rate_limit"} or error.status_code in {500, 502, 503, 504}


def run_benchmark(
    provider: ModelProvider, config: BenchmarkConfig, prompt_ids: Sequence[str], *,
    store: BenchmarkStore, resume: UUID | None = None,
    progress: Callable[[BenchmarkAttempt, int, int], None] | None = None,
    on_start: Callable[[str, Pipeline, int], None] | None = None,
) -> BenchmarkRun:
    """Persist each attempt before moving on. Resume keeps earlier successful answers."""
    target = tuple(dict.fromkeys(prompt_ids))
    if not target or any(key not in CASES for key in target):
        raise BenchmarkError("Select at least one known benchmark prompt.")
    with store.writer():
        attempts = store.read_attempts()
        if resume is None:
            run = BenchmarkRun(config=config, prompt_ids=target)
        else:
            run = store.read_run(resume)
            if config != run.config:
                raise BenchmarkError("Current models, dataset, pricing, limits, or pacing differ from the saved run.")
            run.prompt_ids = tuple(dict.fromkeys((*run.prompt_ids, *target)))
        run.stopped_reason = None
        store.write_run(run)

        by_key: dict[tuple[str, str], list[BenchmarkAttempt]] = {}
        for row in attempts:
            if row.run_id == run.run_id:
                by_key.setdefault((row.prompt_id, row.mode), []).append(row)
        done = sum(any(row.completed for row in rows) for rows in by_key.values())
        total = len(run.prompt_ids) * len(MODES)
        # Use dataset parity so a prompt keeps its order when quick runs expand.
        order = (*QUICK_IDS, *(key for key in CASES if key not in QUICK_IDS))
        positions = {key: index for index, key in enumerate(order)}
        delay = 0.0
        for key in run.prompt_ids:
            modes = MODES if positions[key] % 2 == 0 else MODES[::-1]
            for mode in modes:
                rows = by_key.setdefault((key, mode), [])
                if any(row.completed for row in rows):
                    continue
                for retry in range(config.max_retries + 1):
                    if delay:
                        sleep(delay)
                    if on_start is not None:
                        on_start(key, mode, len(rows) + 1)
                    row, failures = _execute(CASES[key], mode, len(rows) + 1, run, provider)
                    rows.append(row)
                    attempts.append(row)
                    store.write_attempts(attempts)
                    if row.completed:
                        done += 1
                    if progress is not None:
                        progress(row, done, total)
                    categories = {error.category for error in failures}
                    blocked = sorted(categories & _STOP_ERRORS)
                    if blocked:
                        run.stopped_reason = f"Gemini {blocked[0]}; resume after resolving provider availability."
                        store.write_run(run)
                        return run
                    delay = config.pace_seconds
                    if row.success or not failures or not all(map(_transient, failures)):
                        break
                    if retry == config.max_retries:
                        if "rate_limit" in categories:
                            run.stopped_reason = "Gemini rate limit persisted after bounded retries."
                            store.write_run(run)
                            return run
                        break
                    delay = max(delay, 2.0 * (retry + 1))
        if done != total:
            run.stopped_reason = "Some executions were partial or failed. Resume to try unfinished executions."
        store.write_run(run)
        return run


def configured_benchmark(
    provider: GeminiProvider, settings: GeminiSettings, pricing: Mapping[str, ModelPricing], *,
    pace_seconds: float = 0.75, max_retries: int = 1,
) -> BenchmarkConfig:
    return BenchmarkConfig(
        model_ids=provider.resolve_models(provider.discover_models()), dataset_fingerprint=dataset_fingerprint(),
        timeout_ms=settings.timeout_ms, pricing=dict(pricing), pace_seconds=pace_seconds, max_retries=max_retries,
    )


def main() -> int:
    from benchmarks.analysis import summarize
    from dashboard import PRICING_PATH, load_pricing

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("quick", "full"))
    parser.add_argument("--prompts", nargs="+", choices=tuple(CASES))
    parser.add_argument("--resume", type=UUID)
    parser.add_argument("--pace", type=float, default=0.75)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--output", type=Path, default=BENCHMARK_PATH)
    args = parser.parse_args()
    if args.mode and args.prompts:
        parser.error("Use either --mode or --prompts.")
    store = BenchmarkStore(args.output)
    provider = None
    try:
        target = args.prompts or (
            tuple(CASES) if args.mode == "full" else (
                store.read_run(args.resume).prompt_ids if args.resume and args.mode is None else QUICK_IDS
            )
        )
        pricing, invalid = load_pricing(PRICING_PATH)
        if invalid:
            raise BenchmarkError("The local pricing file is invalid.")
        settings = GeminiSettings.from_env()
        provider = GeminiProvider(settings)
        config = configured_benchmark(provider, settings, pricing, pace_seconds=args.pace, max_retries=args.max_retries)
        run = run_benchmark(
            provider, config, target, store=store, resume=args.resume,
            progress=lambda row, done, total: print(
                f"{row.run_id} {row.prompt_id}/{row.mode} #{row.attempt} "
                f"{'complete' if row.completed else 'partial' if row.success else 'failed'} "
                f"· {row.latency_ms:.0f} ms · {done}/{total} complete",
                flush=True,
            ),
        )
        summary = summarize(run, store.read_attempts())
        print(summary.model_dump_json(indent=2))
        return int(not summary.complete)
    except (BenchmarkError, ProviderError, OSError, ValidationError):
        print("Benchmark could not start or resume. Check the saved run, local configuration and provider access.")
        return 1
    finally:
        if provider is not None:
            provider.close()


if __name__ == "__main__":
    from benchmarks.runner import main as cli_main

    raise SystemExit(cli_main())
