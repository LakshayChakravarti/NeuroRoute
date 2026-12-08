"""FastAPI adapter for the existing orchestration engine and published evidence."""

import os
from functools import lru_cache
from threading import Lock
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.schemas import InferenceRequest, PublishedBenchmark, SystemStatus
from benchmarks.analysis import summarize
from benchmarks.dataset import CASES
from benchmarks.runner import BenchmarkError, BenchmarkStore, export_csv
from core.executor import ExecutionEngine, ExecutionResult
from core.metrics import ExecutionMetrics
from core.planner import ExecutionLimits
from core.providers import GeminiProvider, GeminiSettings, ProviderError
from dashboard import METRICS_DIRECTORY, PRICING_PATH, ROOT, load_history, load_pricing

app = FastAPI(title="NeuroRoute V2", version="2.0.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"], www_redirect=False)
_ORIGINS = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 8000)}
_LOOPBACK_CLIENTS = {"127.0.0.1", "::1"}
_INFERENCE_LOCK = Lock()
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


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, _exc: RequestValidationError) -> JSONResponse:
    detail = (
        "Send a prompt between 1 and 10,000 characters and a confidence threshold between 0 and 1."
        if request.url.path == "/api/inference" else "The request contains invalid input."
    )
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/api/system", response_model=SystemStatus)
def system() -> SystemStatus:
    settings = _settings()
    models = {role: (getattr(settings, f"{role}_model") or None) if settings else None
              for role in ("fast", "advanced", "verifier")}
    return SystemStatus(credentials_configured=settings is not None,
                        live_enabled=settings is not None and _live_enabled(), models=models)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/inference", response_model=ExecutionResult)
def inference(payload: InferenceRequest, request: Request, response: Response) -> ExecutionResult:
    origin = request.headers.get("origin")
    if not request.client or request.client.host not in _LOOPBACK_CLIENTS or (origin and origin not in _ORIGINS):
        raise HTTPException(403, "Live inference is limited to the local workspace.")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Live inference requires the local workspace.")
    settings = _settings()
    if settings is None:
        raise HTTPException(503, "Gemini settings are unavailable. Configure GEMINI_API_KEY on the server.")
    if not _live_enabled():
        raise HTTPException(503, "Live mode is disabled. Start the local API with NEUROROUTE_V2_LIVE=1.")
    if not _INFERENCE_LOCK.acquire(blocking=False):
        raise HTTPException(429, "An inference is already running. Wait for it to finish.")

    provider = None
    try:
        pricing, invalid_pricing = load_pricing(PRICING_PATH)
        provider = GeminiProvider(settings)
        result = ExecutionEngine(provider, pricing=pricing, metrics_directory=METRICS_DIRECTORY).run(
            payload.prompt, ExecutionLimits(confidence_threshold=payload.confidence_threshold),
        )
        if invalid_pricing:
            result.warnings.append("Pricing configuration could not be read. Cost is unavailable.")
        response.headers["Cache-Control"] = "no-store"
        return result
    except (ProviderError, OSError, ValueError):
        raise HTTPException(502, "The inference could not start. Check local Gemini configuration.") from None
    finally:
        try:
            if provider is not None:
                provider.close()
        finally:
            _INFERENCE_LOCK.release()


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


@app.get("/api/benchmark.csv")
def benchmark_csv() -> Response:
    return Response(export_csv(_published().attempts), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="neuroroute-benchmark.csv"'})


@app.get("/api/history", response_model=list[ExecutionMetrics])
def history() -> list[ExecutionMetrics]:
    records, _ = load_history(METRICS_DIRECTORY, ())
    return records[-100:]


@app.get("/api/metrics/{run_id}", response_model=ExecutionMetrics)
def metrics(run_id: UUID) -> ExecutionMetrics:
    try:
        return ExecutionMetrics.model_validate_json((METRICS_DIRECTORY / f"{run_id}.json").read_bytes())
    except FileNotFoundError:
        raise HTTPException(404, "Execution metrics were not found.") from None
    except (OSError, ValidationError):
        raise HTTPException(503, "Execution metrics are unavailable.") from None
