# NeuroRoute

Read PROJECT_CONTEXT.md for requirements and phase order. Use Python 3.11+
and the existing Streamlit, Gemini, Pydantic, pandas, and pytest stack.

## Repository

- GitHub repository is `https://github.com/LakshayChakravarti/NeuroRoute.git`.
- The primary branch is `main`. Keep phase checkpoints in Git and push
  through `origin` without rewriting remote history.
- Phases 1 and 2 are complete. Phase 3 is plan execution, confidence
  evaluation, tool integration and execution metrics.

## Phase 1

- core/providers.py implements Gemini model discovery, role selection,
  inference, latency, token usage, and sanitized errors.
- scripts/gemini_smoke.py discovers available models and makes a separate
  inference request for each role. The verifier defaults to the advanced
  model. If only one tier is discovered, roles can share the same model ID.
- tests/test_providers.py exercises provider behavior with mocked SDK calls.
- Execution, UI, and benchmarks follow in the phases defined in
  PROJECT_CONTEXT.md.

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

## Phase 2

- `core.complexity.assess_complexity(prompt)` returns a validated
  `ComplexityAssessment` and rejects blank input. The score is 5 plus capped
  points for length, structure, reasoning, task type, math, retrieval,
  ambiguity, risk, constraints and dependencies, capped at 100. Scores below
  30 are SIMPLE, scores from 30 to 59 are MEDIUM, and the rest are COMPLEX.
  Numeric expressions are returned separately for the calculator.
- `core.planner.build_plan(assessment, limits=None)` returns a JSON-roundtrippable
  `ExecutionPlan`. Retrieval and calculator nodes precede the answer when
  needed. Simple and medium prompts start with the fast role. Complex prompts
  start with the advanced role. The verifier is added when assessment flags
  explicit verification, risk or sufficiently involved reasoning, math or
  retrieval, and the call budget allows it. Model roles map to provider
  configuration and carry no comparative capability guarantee.
- Medium tasks can escalate once to the advanced role below the configured
  confidence threshold. Confidence comes from the verifier when scheduled
  and the initial answer otherwise. Missing confidence blocks escalation.
  Defaults are threshold 0.70, at most 3 model calls and at most 1 escalation.
  Verification takes priority over escalation when the budget cannot fit both.
  The plan validates order, dependencies, condition sources and budgets.
- Phase 3 should walk `plan.nodes` in order, call `plan.should_execute` with
  successful dependency IDs, per-node confidence and attempt counts, and
  dispatch by node type. Count attempts before invocation, including failures.
  Use the original prompt for retrieval, `plan.calculator_expressions` for
  bounded arithmetic, and dependency outputs for model context. Failed
  dependencies block their downstream nodes. Record all statuses and metrics.
- Scoring is deterministic and text-based. It can miss implicit intent,
  external references and arithmetic in prose. The analyser identifies
  calculator input without evaluating it. Actual tools, confidence scoring
  and plan execution belong to Phase 3.

Phase 2 verification passed all 44 tests, including the 13 Gemini provider
tests. No new dependencies were needed.
