# NeuroRoute

Read PROJECT_CONTEXT.md for requirements and phase order. Use Python 3.11+
and the existing Streamlit, Gemini, Pydantic, pandas, and pytest stack.

## Repository

- GitHub repository is `https://github.com/LakshayChakravarti/NeuroRoute.git`.
- The primary branch is `main`. Keep phase checkpoints in Git and push
  through `origin` without rewriting remote history.
- Phases 1 through 6 cover the provider, routing, execution, dashboard,
  fixed-versus-adaptive benchmark, and submission materials.

## Phase 1

- core/providers.py implements Gemini model discovery, role selection,
  inference, latency, token usage, and sanitized errors.
- scripts/gemini_smoke.py discovers available models and makes a separate
  inference request for each role. The verifier defaults to the advanced
  model. If only one tier is discovered, roles can share the same model ID.
- tests/test_providers.py exercises provider behavior with mocked SDK calls.
- The dashboard and benchmarks follow in the phases defined in PROJECT_CONTEXT.md.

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
    .\.venv\Scripts\python.exe -m scripts.pipeline_smoke --smoke
    .\.venv\Scripts\python.exe -m scripts.pipeline_smoke --prompt "Calculate (18 + 6) * 3." --metrics-dir .local/metrics
    .\.venv\Scripts\python.exe -m streamlit run app.py
    .\.venv\Scripts\python.exe -m benchmarks.runner --mode quick
    .\.venv\Scripts\python.exe -m benchmarks.runner --mode full --resume <run-uuid>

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
- Scoring is deterministic and text-based. It can miss implicit intent,
  external references and arithmetic in prose.

Phase 2 verification passed all 44 tests, including the 13 Gemini provider
tests. No new dependencies were needed.

## Phase 3

- Use `ExecutionEngine(provider, knowledge_base=..., pricing=..., metrics_directory=...)`
  from `core.executor`. Call `run(prompt, limits=None)` for adaptive
  orchestration or `execute(prompt, assessment, plan)` to run a validated
  plan directly. The caller owns the provider lifecycle. Both return an
  `ExecutionResult` with assessment, plan, tool artifacts, model responses,
  confidence, node traces, escalation records, final answer and metrics.
- The engine dispatches nodes in planner order using `plan.should_execute`.
  Upstream dependencies supply model context. Failed nodes block dependent
  nodes. All model attempts, including verifier calls and failures, consume
  the budget. A valid verifier response can trigger a planned escalation.
  Failed or malformed verification leaves the local score and blocks an
  escalation that requires verifier confidence. A revision is selected when
  its local score meets or exceeds the existing answer's local score.
- `tools.calculator.calculate(expression)` evaluates bounded numeric ASTs
  with Decimal arithmetic. It handles +, -, *, /, %, **, unary signs and
  parentheses. Exponents must be integers between -32 and 32. Extraction
  recognizes common numeric expressions and percentages, and can miss prose
  or symbolic math. Rejected calculations block dependent answers.
- `tools.retrieval.retrieve(query, directory)` ranks local TXT and Markdown
  passages by weighted lexical overlap. The default `knowledge_base/`
  contains fictional handbook, travel and product material. Chunk IDs are
  stable for a given document layout. Results can include weak matches and
  have limited synonym coverage. No internet access is involved.
- `core.evaluator` applies local checks for relevance, completeness, requested
  format, uncertainty and tool agreement. The verifier role is called with
  a JSON response schema and its response is validated. Both confidence modes
  are approximate indicators. Revisions are scored locally rather than using
  a second verifier call.
- `ExecutionMetrics` contains run and node latency, model attempts and
  completions, model IDs, reported token totals and usage coverage, tool
  invocations, escalations, path, node statuses and final confidence. Run success
  means an answer was available. Inspect node statuses for partial failures.
  Optional `ModelPricing` uses USD per million tokens and includes reported
  thought tokens in output pricing. An estimate is unavailable if any model
  attempt lacks pricing or input/output counts. Latency excludes metrics-file
  I/O. Optional persistence writes one atomic JSON file per run, named with
  its UUID. Only metrics are stored, including for failed runs.

### Verification

All 88 automated tests passed, including the original 44. No new dependencies.
Four live smoke checks passed using the Phase 1 IDs.

| Prompt | Executed path | Result | Latency | Confidence | Reported tokens |
|---|---|---|---:|---|---:|
| Capital of Japan | Fast | Tokyo | 1.039 s | 0.86 heuristic | 15 |
| Calculate (18 + 6) * 3 | Calculator, Fast | 72 | 0.605 s | 0.86 heuristic | 124 |
| Handbook annual leave | Retrieval, Fast | 18 days for full-time staff, cited handbook #3 | 0.956 s | 0.86 heuristic | 374 |
| Migration trade-offs | Advanced, Verifier | Ranked table and verifier judgment | 20.011 s | 1.00 verifier | 1,820 |

One live freight comparison at threshold 0.90 executed Fast then Advanced in
13.960 s (3,748 reported tokens). The escalation used 9.173 s and 2,682 tokens.
The heuristic stayed at 0.86 and the response carried an uncertainty warning.
The advanced role is configured for a Flash preview model and its relative
capability has not been established by these runs.

## Phase 4

- `app.py` is the Streamlit entry point. It uses `dashboard.py` for local
  metadata loading, CSV-ready analytics, and DOT graph generation.
  `.streamlit/config.toml` sets the dark theme and hides uncaught error details.
- **Overview** shows the configured model roles and observed aggregates.
  **AI Playground** runs `ExecutionEngine.run` on submit and displays the
  response, plan, confidence and tool evidence. Examples set widget values
  without invoking Gemini. Escalation sets the threshold to 0.90.
- **Execution Graph** uses the actual plan dependencies and node traces.
  The timeline also works independently of Graphviz. Full traces and prompts
  are retained in the current session for at most 30 runs. They are cleared
  on a new browser session.
- **Analytics** combines session records with metadata JSON in
  `.local/metrics/`, keyed by run ID. Records contain a UTC timestamp and
  complexity category for new runs. Older metadata may lack complexity.
  Missing token and pricing data stays unavailable. The CSV includes
  metadata only. Optional pricing in `.local/pricing.json` is a JSON object
  keyed by model ID, with `input_usd_per_million`, `output_usd_per_million`,
  and optional `cached_input_usd_per_million` for each entry.
- **Benchmark** supports new and resumed runs, real comparison charts,
  response review, and CSV export. A fresh checkout displays the checked-in
  evidence until it has local benchmark records. See Phase 5 below.

Verified on Streamlit 1.68.0 with 95 automated tests, including the 88 backend
tests and 7 dashboard tests. Chrome rendered all five sections. One live
calculator request returned 72 using the calculator and gemini-3.5-flash-lite,
with 1.85 s end-to-end latency and 125 reported tokens. The graph and Analytics
displayed the same execution. Benchmark showed its empty state.

## Phase 5

- `benchmarks/dataset.py` defines 12 public prompts: three simple, three
  medium, two complex, two arithmetic, and two fictional local-document
  questions. Quick mode uses five prompts spanning those categories.
  Override the subset with `--prompts capital distance freight arithmetic leave`.
- `benchmarks/runner.py` sends each fixed prompt verbatim to the configured
  advanced model with default generation settings. Adaptive runs call
  `ExecutionEngine.run` with the same input. The engine may add tool context
  and call a verifier. The benchmark compares complete pipelines.
- Each attempt is written atomically to `.local/benchmark/results.csv`.
  Manifests under `.local/benchmark/runs/` identify target prompt IDs, model
  roles, the dataset and knowledge-base fingerprint, pricing rules, execution
  limits, retry budget, and pacing. The runner alternates pipeline order by
  prompt. It defaults to 0.75 seconds between sequential attempts, at most one
  retry on transient failures, and an immediate stop on quota or configuration
  failures. Resume with `--resume <run-uuid>` or use the Benchmark page. Add
  `--mode full` to extend a quick run. Completed executions are reused and
  setup mismatches are rejected. Incomplete and failed attempts remain visible.
- `benchmarks/analysis.py` groups attempts by prompt and pipeline. Latency
  and model calls include all attempts, excluding time waiting between
  attempts. Relative changes use completed pairs only. Token comparisons
  additionally require reported totals for every call on both sides. Costs
  require pricing coverage and the necessary token counts.
- Objective checks compare normalized city names, numeric results, or the
  expected fact from a local document. Citations are recorded separately from
  fact checks. Indeterminate answers are excluded from the objective pass
  denominator. The fixed pipeline has no access to the local documents.
  The response-review tab shows raw answers and a rubric for human grading.
  Confidence scores remain separate from correctness. No model judge runs.
- The live five-prompt quick benchmark completed after one partial adaptive
  verifier call was recovered on resume. The full benchmark reused those
  results and completed 12/12 pairs. Fixed versus adaptive mean latency was
  6.41 s versus 4.83 s, with 12 versus 16 model attempts and 12,679 versus
  11,808 observed tokens. Across 11 fully covered pairs, reported token use
  was 22.1% lower for adaptive. Objective scores were 5/6 versus 6/6. The
  retrieval cases drove the latency difference. Non-retrieval means were
  5.58 s fixed and 5.61 s adaptive. Costs were unavailable.
- All 110 automated tests passed. The Benchmark page loaded all 12 actual
  pairs, response review, and the CSV export from persisted results.

## Phase 6

- The root README covers architecture, benchmark methodology and results,
  local setup, deployment, and known limits. The architecture is also in
  `docs/architecture.svg`. Demo, deployment, submission and interview
  materials are under `docs/`.
- Local `.env` and process environment settings remain supported. The app
  also accepts a nested `[neuroroute]` Streamlit secrets table. Use
  `NEUROROUTE_ENABLE_LIVE = false` for a public read-only demonstration.
  This disables both inference and new benchmark runs. Published results
  and CSV download work without credentials. A safe template is at
  `.streamlit/secrets.toml.example`.
- The final automated suite passed 113 tests. The fresh app started on
  localhost and the published benchmark figures were checked against the
  evidence. Screenshot instructions and filenames are in
  `docs/screenshots/README.md`. The Chrome export did not produce verified
  PNG files in this environment.
- Remaining external steps are to capture the submission screenshots,
  record and upload the demo, deploy with the read-only settings if needed,
  fill the two URL placeholders, and submit through the hackathon portal.

## NeuroRoute V2 foundation

- V2 lives on `neuroroute-v2`. The `v1.0-stable` tag marks `090bf54` on
  `main`. The Streamlit app is still available with the original launch
  command and continues to use the same core and evidence.
- `frontend/` uses React, Vite and TypeScript with custom CSS, Framer
  Motion, React Flow, Recharts and Lucide. The interface uses a warm
  canvas, lime/lavender/coral/sky panels, ink borders and offset shadows.
  Motion honors reduced-motion preferences. React Flow lays out actual
  dependencies and maps actual trace statuses to the graph.
- FastAPI in `api/` adapts the existing engine, published evidence and
  local metadata. Routes are `GET /api/health`, `GET /api/system`,
  `POST /api/inference`, `GET /api/benchmark`, `GET /api/benchmark.csv`,
  `GET /api/history`, and `GET /api/metrics/{run_id}`. Inference takes `prompt` and
  `confidence_threshold`. Full traces live in the current browser session.
  History contains only recorded metadata.
- From the repository root, install with
  `python -m pip install -r requirements-v2.txt` in the virtual environment
  and `npm.cmd ci --prefix frontend` on Windows. Use Node 20.19+ or 22.12+.
- Start the API and frontend in separate terminals:

      .\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
      npm.cmd run dev --prefix frontend

  Open `http://127.0.0.1:5173`. Use `$env:NEUROROUTE_V2_LIVE='1'` in the
  API terminal before startup to opt into live inference with the already
  configured Gemini key. The API honors `NEUROROUTE_ENABLE_LIVE=false`.
  It binds to loopback in the documented launch, checks local request host,
  client and browser origin, and allows one inference at a time per process.
  Keep live mode off on a public deployment. The Vite proxy handles local
  browser connectivity without a permissive CORS configuration.
- Verify with `npm.cmd run build --prefix frontend` and
  `.\.venv\Scripts\python.exe -m pytest -q`. Published evidence is read
  directly from `evidence/phase5/` and stays available in read-only mode.
  V2 verification passed 117 Python tests, including the 113 stable tests.
  Chrome rendered all six views. A live Playground request returned 72
  via Calculator → Fast model in 1.12 s with 125 provider-reported tokens.
  The graph showed the same plan and the run appeared in Analytics.
- Overview, Playground, Execution Graph, Analytics and Benchmark use actual
  data. Inference Arena is a labeled foundation and links to published
  comparisons. Live inference currently returns a complete serialized result.
  The next phase can add execution events, a live Arena comparison, and
  configurable routing policies while preserving validated plan limits.
