"""Gemini inference, model discovery, and provider-reported invocation metrics."""

import logging
import math
import os
import re
from collections import ChainMap
from collections.abc import Mapping
from pathlib import Path
from time import perf_counter
from typing import Literal

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, SecretStr

ModelRole = Literal["fast", "advanced", "verifier"]
_LOGGER = logging.getLogger(__name__)


def normalize_model_id(value: str) -> str:
    return value.strip().removeprefix("models/")


class GeminiSettings(BaseModel):
    api_key: SecretStr
    fast_model: str = ""
    advanced_model: str = ""
    verifier_model: str = ""
    timeout_ms: int = 30_000

    @classmethod
    def from_env(cls, fallback: Mapping[str, str] | None = None) -> "GeminiSettings":
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        values = ChainMap(os.environ, fallback or {})
        api_key = values.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ProviderError("configuration", "Set GEMINI_API_KEY in the repository's .env file.")
        try:
            seconds = float(values.get("GEMINI_TIMEOUT_SECONDS", "30"))
            if not math.isfinite(seconds) or not 0.001 <= seconds <= 3600:
                raise ValueError
        except ValueError:
            raise ProviderError(
                "configuration", "GEMINI_TIMEOUT_SECONDS must be between 0.001 and 3600."
            ) from None
        return cls(
            api_key=SecretStr(api_key),
            fast_model=normalize_model_id(values.get("GEMINI_FAST_MODEL", "")),
            advanced_model=normalize_model_id(values.get("GEMINI_ADVANCED_MODEL", "")),
            verifier_model=normalize_model_id(values.get("GEMINI_VERIFIER_MODEL", "")),
            timeout_ms=round(seconds * 1000),
        )


class ProviderError(Exception):
    def __init__(
        self, category: str, message: str, *, model_id: str | None = None,
        latency_ms: float | None = None, status_code: int | None = None,
        usage: "TokenUsage | None" = None,
    ):
        super().__init__(message)
        self.category = category
        self.model_id = model_id
        self.latency_ms = latency_ms
        self.status_code = status_code
        self.usage = usage


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None
    thought_tokens: int | None = None


class InferenceResult(BaseModel):
    role: ModelRole
    model_id: str
    model_version: str | None = None
    text: str
    latency_ms: float
    usage: TokenUsage | None = None


def translate_error(
    exc: Exception, start: float, model_id: str | None = None,
) -> ProviderError:
    status = getattr(exc, "code", None)
    code = status if type(status) is int and 100 <= status <= 599 else None
    # Inspect service details for classification only. They can contain secrets.
    detail = str(getattr(exc, "message", "")).casefold()
    if code in (401, 403) or "api_key_invalid" in detail or "api key not valid" in detail:
        category, message = "authentication", "Gemini rejected the credentials or permissions."
    elif code == 429 and any(term in detail for term in ("quota", "billing", "resource_exhausted")):
        category, message = "quota_exhausted", "Gemini reported a quota or billing limit."
    elif code == 429:
        category, message = "rate_limit", "Gemini rate limit reached."
    elif code in (408, 504) or isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        category, message = "timeout", "Gemini request timed out."
    elif code == 404 or (code == 400 and "model" in detail and "not supported" in detail):
        category, message = "model_unavailable", "Gemini model or API endpoint is unavailable."
    elif isinstance(exc, httpx.RequestError):
        category, message = "connection", "Could not reach Gemini."
    elif code == 400:
        category, message = "api_error", "Gemini rejected the request parameters."
    elif code is not None and code >= 500:
        category, message = "api_error", "Gemini returned an upstream server error."
    else:
        category, message = "api_error", "Gemini request failed."
    return ProviderError(
        category, message, model_id=model_id, latency_ms=(perf_counter() - start) * 1000,
        status_code=code,
    )


class GeminiProvider:
    def __init__(self, settings: GeminiSettings):
        self.settings = settings
        self.client = genai.Client(
            api_key=settings.api_key.get_secret_value(),
            vertexai=False,
            http_options=types.HttpOptions(
                timeout=settings.timeout_ms, retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self._models: dict[ModelRole, str] = {}

    def close(self) -> None:
        self.client.close()

    def _log_failure(self, operation: str, error: ProviderError) -> None:
        model = error.model_id or ""
        key = self.settings.api_key.get_secret_value()
        safe_model = model if re.fullmatch(r"gemini-[a-z0-9.-]{1,100}", model) and key not in model else None
        _LOGGER.warning("Gemini %s failed model=%s upstream_status=%s category=%s description=%s",
                        operation, safe_model, error.status_code, error.category, error)

    def discover_models(self) -> list[str]:
        start = perf_counter()
        try:
            return sorted({
                normalize_model_id(model.name)
                for model in self.client.models.list(config=types.ListModelsConfig(page_size=100))
                if model.name and "generateContent" in (model.supported_actions or [])
            })
        except (errors.APIError, httpx.RequestError, TimeoutError) as exc:
            failure = translate_error(exc, start)
            self._log_failure("discovery", failure)
            raise failure from None

    def resolve_models(self, available: list[str]) -> dict[ModelRole, str]:
        # Auto-select general-purpose text models. Explicit settings can select
        # other generateContent models, subject to successful inference.
        candidates = [
            model for model in sorted(available, reverse=True)
            if model.startswith("gemini-") and not any(
                word in model for word in
                ("image", "audio", "tts", "live", "robotics", "computer-use", "embedding",
                 "research", "custom", "vision", "omni", "transcribe", "nano-banana")
            )
        ]
        ranked = sorted(
            candidates,
            key=lambda model: ("preview" in model or "exp" in model, "latest" in model),
        )
        fast = next((model for model in ranked if "flash" in model), None)
        advanced = next((model for model in ranked if "-pro" in model), None)
        configured = self.settings.fast_model or self.settings.advanced_model or self.settings.verifier_model
        fallback = next(iter(ranked), configured)
        resolved: dict[ModelRole, str] = {}
        for role, model in (
            ("fast", self.settings.fast_model or fast or advanced or fallback),
            ("advanced", self.settings.advanced_model or advanced or fast or fallback),
            ("verifier", self.settings.verifier_model or advanced or fast or fallback),
        ):
            if not model or model not in available:
                failure = ProviderError(
                    "model_unavailable", f"No available generateContent model for role {role}.",
                )
                self._log_failure("model resolution", failure)
                raise failure
            resolved[role] = model
        self._models = resolved
        return resolved.copy()

    def generate(
        self, role: ModelRole, prompt: str, *,
        config: types.GenerateContentConfig | None = None,
    ) -> InferenceResult:
        if not self._models:
            self.resolve_models(self.discover_models())
        model_id = self._models[role]
        start = perf_counter()
        try:
            response = self.client.models.generate_content(
                model=model_id, contents=prompt, config=config,
            )
        except (errors.APIError, httpx.RequestError, TimeoutError) as exc:
            failure = translate_error(exc, start, model_id)
            self._log_failure("generation", failure)
            raise failure from None
        latency = (perf_counter() - start) * 1000
        metadata = response.usage_metadata
        usage = None if metadata is None else TokenUsage(
            prompt_tokens=metadata.prompt_token_count,
            output_tokens=metadata.candidates_token_count,
            total_tokens=metadata.total_token_count,
            cached_tokens=metadata.cached_content_token_count,
            thought_tokens=metadata.thoughts_token_count,
        )
        response_text = response.text
        if not response_text or not response_text.strip():
            failure = ProviderError(
                "empty_response", "Gemini returned no text.",
                model_id=model_id, latency_ms=latency, usage=usage,
            )
            self._log_failure("generation", failure)
            raise failure
        return InferenceResult(
            role=role, model_id=model_id, model_version=response.model_version,
            text=response_text, latency_ms=latency, usage=usage,
        )
