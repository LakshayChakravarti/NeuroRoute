"""FastAPI adapter for the existing orchestration engine and published evidence."""

import os
import re
from collections import deque
from contextlib import contextmanager
from functools import lru_cache
from threading import Lock
from time import monotonic
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.arena import compare
from api.frontend import Frontend
from api.schemas import InferenceRequest, PublishedBenchmark, ReplayCatalog, ReplayExample, RoutePreview, SystemStatus
from api.streaming import stream
from benchmarks.analysis import summarize
from benchmarks.dataset import CASES
from benchmarks.runner import BenchmarkError, BenchmarkStore, export_csv
from core.executor import ExecutionEngine, ExecutionResult
from core.complexity import assess_complexity
from core.events import EventEmitter
from core.metrics import ExecutionMetrics
from core.planner import POLICIES, RoutingPolicy, build_plan
from core.providers import GeminiProvider, GeminiSettings, ProviderError
from dashboard import METRICS_DIRECTORY, PRICING_PATH, ROOT, load_history, load_pricing

app = FastAPI(title="NeuroRoute V2", version="2.0.0")
_LOCAL_HOSTS = {"localhost", "127.0.0.1"}
_PUBLIC_HOSTS = {
    host.strip().lower() for host in os.getenv("NEUROROUTE_PUBLIC_HOSTS", "").split(",")
    if re.fullmatch(r"[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*", host.strip())
}
app.add_middleware(Frontend)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(_LOCAL_HOSTS | _PUBLIC_HOSTS), www_redirect=False)
_ORIGINS = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 8000)}
_LOOPBACK_CLIENTS = {"127.0.0.1", "::1"}
_INFERENCE_LOCK = Lock()
_HOSTED_LIMIT_LOCK = Lock()
_HOSTED_ATTEMPTS: deque[float] = deque()
_HOSTED_REQUEST_LIMIT = 10
_HOSTED_WINDOW_SECONDS = 3600
_EVIDENCE = ROOT / "evidence" / "phase5" / "results.csv"
_PUBLISHED_RUN = UUID("80981cc6-8b28-4fc0-bb1f-f297d92e4dfd")


def _settings() -> GeminiSettings | None:
    try:
        return GeminiSettings.from_env()
    except ProviderError:
        return None


def _live_enabled() -> bool:
    opt_in = os.getenv("NEUROROUTE_V2_LIVE", "").strip().lower() in {"1", "true"}
    app_enabled = os.getenv("NEUROROUTE_ENABLE_LIVE", "true").strip().lower() in {"1", "true", "yes", "on"}
    return opt_in and app_enabled


def _hosted_live(host: str | None) -> bool:
    return host in _PUBLIC_HOSTS and os.getenv("NEUROROUTE_HOSTED_LIVE", "").strip().lower() in {"1", "true"}


def _local_client(request: Request) -> bool:
    return (request.url.hostname in _LOCAL_HOSTS and request.client is not None
            and request.client.host in _LOOPBACK_CLIENTS)


def _reserve_hosted_request() -> None:
    with _HOSTED_LIMIT_LOCK:
        now = monotonic()
        while _HOSTED_ATTEMPTS and now - _HOSTED_ATTEMPTS[0] >= _HOSTED_WINDOW_SECONDS:
            _HOSTED_ATTEMPTS.popleft()
        if len(_HOSTED_ATTEMPTS) >= _HOSTED_REQUEST_LIMIT:
            retry_after = int(_HOSTED_WINDOW_SECONDS - (now - _HOSTED_ATTEMPTS[0])) + 1
            raise HTTPException(429, "Hosted demo usage limit reached. Try Route Preview or Recorded Replay.",
                                headers={"Retry-After": str(retry_after)})
        _HOSTED_ATTEMPTS.append(now)


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, _exc: RequestValidationError) -> JSONResponse:
    detail = (
        "Send a prompt between 1 and 10,000 characters and a confidence threshold between 0 and 1."
        if request.url.path.startswith(("/api/inference", "/api/arena", "/api/preview")) else "The request contains invalid input."
    )
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/api/system", response_model=SystemStatus)
def system(request: Request) -> SystemStatus:
    settings = _settings()
    models = {role: (getattr(settings, f"{role}_model") or None) if settings else None
              for role in ("fast", "advanced", "verifier")}
    return SystemStatus(credentials_configured=settings is not None,
                        live_enabled=settings is not None and _live_enabled()
                        and (_local_client(request) or _hosted_live(request.url.hostname)), models=models)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _authorize(request: Request) -> GeminiSettings:
    host = request.url.hostname
    local = _local_client(request)
    hosted = not local and _hosted_live(host)
    origin = request.headers.get("origin")
    same_origin = f"{request.url.scheme}://{request.url.netloc}"
    if hosted:
        # TLS terminates at Render. Match the configured HTTPS origin without trusting forwarded headers.
        valid_origin = origin == f"https://{host}"
    else:
        valid_origin = local and (not origin or origin in _ORIGINS or origin == same_origin)
    if not valid_origin or request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Live inference requires an authorized workspace origin.")
    settings = _settings()
    if settings is None:
        raise HTTPException(503, "Gemini settings are unavailable. Configure GEMINI_API_KEY on the server.")
    if not _live_enabled():
        raise HTTPException(503, "Live mode is disabled.")
    if hosted:
        _reserve_hosted_request()
    return settings


@contextmanager
def _engine(settings: GeminiSettings, *, persist: bool = True, prepare_models: bool = False):
    if not _INFERENCE_LOCK.acquire(blocking=False):
        raise HTTPException(429, "An inference is already running. Wait for it to finish.")
    provider = None
    try:
        pricing, invalid_pricing = load_pricing(PRICING_PATH)
        provider = GeminiProvider(settings)
        if prepare_models:
            provider.resolve_models(provider.discover_models())
        yield ExecutionEngine(provider, pricing=pricing, metrics_directory=METRICS_DIRECTORY if persist else None), invalid_pricing
    finally:
        try:
            if provider is not None:
                provider.close()
        finally:
            _INFERENCE_LOCK.release()


@app.get("/api/policies", response_model=list[RoutingPolicy])
def policies() -> list[RoutingPolicy]:
    return list(POLICIES.values())


@app.post("/api/preview", response_model=RoutePreview)
def preview(payload: InferenceRequest, response: Response) -> RoutePreview:
    assessment = assess_complexity(payload.prompt)
    policy = payload.effective_policy()
    plan = build_plan(assessment, policy=policy)
    alternatives = [plan if option.name == policy.name else build_plan(assessment, policy=option)
                    for option in POLICIES.values()]
    response.headers["Cache-Control"] = "no-store"
    return RoutePreview(prompt=payload.prompt, assessment=assessment, plan=plan, alternatives=alternatives)


@app.post("/api/inference", response_model=ExecutionResult)
def inference(payload: InferenceRequest, request: Request, response: Response) -> ExecutionResult:
    settings = _authorize(request)
    try:
        with _engine(settings, persist=_local_client(request)) as (engine, invalid_pricing):
            result = engine.run(payload.prompt, policy=payload.effective_policy())
            if invalid_pricing:
                result.warnings.append("Pricing configuration could not be read. Cost is unavailable.")
    except (ProviderError, OSError, ValueError):
        raise HTTPException(502, "The inference could not start. Check local Gemini configuration.") from None
    response.headers["Cache-Control"] = "no-store"
    return result


@app.post("/api/inference/stream")
def inference_stream(payload: InferenceRequest, request: Request) -> StreamingResponse:
    settings = _authorize(request)
    persist = _local_client(request)

    def work(run_id, send):
        def relay(event):
            if invalid_pricing and (result := event.data.get("result")) is not None:
                result.warnings.append("Pricing configuration could not be read. Cost is unavailable.")
            send(event)

        try:
            with _engine(settings, persist=persist) as (engine, invalid_pricing):
                engine.run(payload.prompt, policy=payload.effective_policy(), on_event=relay, run_id=run_id)
        except HTTPException as exc:
            EventEmitter(run_id, send).emit("execution_failed", error=exc.detail)

    return stream(work)


@app.post("/api/arena/stream")
def arena_stream(payload: InferenceRequest, request: Request) -> StreamingResponse:
    settings = _authorize(request)

    def work(run_id, send):
        events = EventEmitter(run_id, send)
        try:
            events.emit("execution_started", policy=payload.effective_policy())
            with _engine(settings, persist=False, prepare_models=True) as (engine, invalid_pricing):
                result = compare(payload, engine, notify=lambda kind, data: events.emit(kind, **data),
                                 execution_id=run_id)
                if invalid_pricing:
                    result.execution.warnings.append("Pricing configuration could not be read. Cost is unavailable.")
                events.emit("execution_completed" if result.differences else "execution_failed", arena=result)
        except HTTPException as exc:
            events.emit("execution_failed", error=exc.detail)
        except ProviderError as exc:
            if exc.status_code == 429 or exc.category in {"quota_exhausted", "rate_limit"}:
                events.emit("execution_failed", error="Gemini quota or rate limit prevented model discovery.",
                            quota_limited=True)
            else:
                events.emit("execution_failed", error="Gemini could not make the configured models available.")

    return stream(work)


@lru_cache(maxsize=1)
def _published() -> PublishedBenchmark:
    store = BenchmarkStore(_EVIDENCE)
    try:
        run = store.read_run(_PUBLISHED_RUN)
        attempts = [row for row in store.read_attempts() if row.run_id == run.run_id]
        if not attempts:
            raise BenchmarkError("Published evidence is empty.")
    except BenchmarkError:
        raise HTTPException(404, "Published benchmark evidence is unavailable.") from None
    return PublishedBenchmark(
        run_id=str(run.run_id), model_ids=run.config.model_ids, summary=summarize(run, attempts),
        attempts=attempts, prompts={key: CASES[key].prompt for key in run.prompt_ids if key in CASES},
    )


@app.get("/api/benchmark", response_model=PublishedBenchmark)
def benchmark() -> PublishedBenchmark:
    return _published()


@app.get("/api/replay", response_model=ReplayCatalog)
def replay() -> ReplayCatalog:
    evidence = _published()
    cases = {
        "capital": "Factual inference", "arithmetic": "Calculator-assisted inference",
        "leave": "Retrieval-assisted inference", "migration": "Complex reasoning and verification",
    }
    examples = []
    for prompt_id, title in cases.items():
        eligible = [row for row in evidence.attempts if row.prompt_id == prompt_id and row.mode == "adaptive"
                    and row.completed]
        if eligible:
            examples.append(ReplayExample(title=title, prompt=evidence.prompts[prompt_id],
                                          attempt=max(eligible, key=lambda row: row.attempt)))
    return ReplayCatalog(run_id=evidence.run_id, examples=examples)


@app.get("/api/benchmark.csv")
def benchmark_csv() -> Response:
    return Response(export_csv(_published().attempts), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="neuroroute-benchmark.csv"'})


@app.get("/api/history", response_model=list[ExecutionMetrics])
def history(request: Request) -> list[ExecutionMetrics]:
    if request.url.hostname not in _LOCAL_HOSTS:
        return []
    records, _ = load_history(METRICS_DIRECTORY, ())
    return records[-100:]


@app.get("/api/metrics/{run_id}", response_model=ExecutionMetrics)
def metrics(run_id: UUID, request: Request) -> ExecutionMetrics:
    if request.url.hostname not in _LOCAL_HOSTS:
        raise HTTPException(404, "Execution metrics were not found.")
    try:
        return ExecutionMetrics.model_validate_json((METRICS_DIRECTORY / f"{run_id}.json").read_bytes())
    except FileNotFoundError:
        raise HTTPException(404, "Execution metrics were not found.") from None
    except (OSError, ValidationError):
        raise HTTPException(503, "Execution metrics are unavailable.") from None
