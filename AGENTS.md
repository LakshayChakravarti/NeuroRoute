# NeuroRoute

Read PROJECT_CONTEXT.md for requirements and phase order. Use Python 3.11+
and the existing Streamlit, Gemini, Pydantic, pandas, and pytest stack.

## Phase 1

- core/providers.py implements Gemini model discovery, role selection,
  inference, latency, token usage, and sanitized errors.
- scripts/gemini_smoke.py discovers available models and makes a separate
  inference request for each role. The verifier defaults to the advanced
  model. If only one tier is discovered, roles can share the same model ID.
- tests/test_providers.py exercises provider behavior with mocked SDK calls.
- Complexity analysis, planning, execution, UI, and benchmarks follow in
  the phases defined in PROJECT_CONTEXT.md.

Keep GEMINI_API_KEY in the environment or the ignored .env file. Copy
.env.example to .env if needed. Set GEMINI_FAST_MODEL, GEMINI_ADVANCED_MODEL,
and GEMINI_VERIFIER_MODEL to override discovered defaults. Never commit
credentials or expose raw provider errors.

## Commands (PowerShell)

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe -m scripts.gemini_smoke --list-only
    .\.venv\Scripts\python.exe -m scripts.gemini_smoke

The smoke command requires a Gemini API key and network access.

Phase 1 verification used Python 3.12.5 and google-genai 1.75.0.
All 13 provider tests passed, and live discovery and inference succeeded
for three distinct model IDs. The verified local configuration uses
gemini-3.5-flash-lite (fast), gemini-3-flash-preview (advanced), and
gemini-3.1-flash-lite (verifier). Tested Pro options hit quota limits.
The advanced role uses the working Flash preview as a fallback.
Next phase: complexity analyser and execution planner.
