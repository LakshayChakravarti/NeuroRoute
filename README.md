# NeuroRoute

**Adaptive AI Inference Orchestrator**

## NeuroRoute V2

The React workspace shares the Python analyser, planner, calculator, local retrieval, and Gemini provider with the Streamlit app. FastAPI supplies the data and streams real execution events as NDJSON. Playground can inspect those events in React Flow, and Arena runs a fixed baseline followed by the selected adaptive policy.

**Preview Route** evaluates a prompt and compares four validated policy plans without calling Gemini or executing computational nodes. The graph shows planned dependencies and confidence gates. **Recorded Replay** steps through four successful adaptive attempts from the published benchmark. Its source contains ordered node types, recorded answers, and run totals. Node timing, tool outputs, and recorded escalation are unavailable. The benchmark and recorded arithmetic Arena comparison are available in read-only mode.

The published benchmark evaluates the original balanced orchestration configuration. V2 policies have yet to be benchmarked against one another. Gemini quota errors prevented verification of a successful live Arena pair. Monetary cost reduction remains unestablished.

### Run V2

With Python 3.12 and Node 22, install and build from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v2.txt
npm ci --prefix frontend
npm run build --prefix frontend
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open `http://127.0.0.1:8000` for the compiled app and same-origin API. For development, run the same API command and start `npm run dev --prefix frontend` in a second terminal. Open `http://127.0.0.1:5173` to use the Vite proxy. The Streamlit fallback runs with `.\.venv\Scripts\python.exe -m streamlit run app.py`.

Read-only mode is the default and requires no API key. Use an ignored local `.env` for `GEMINI_API_KEY` and optional `GEMINI_FAST_MODEL`, `GEMINI_ADVANCED_MODEL`, and `GEMINI_VERIFIER_MODEL` role overrides. For local live mode, set `NEUROROUTE_V2_LIVE=1` in the server process environment and keep `NEUROROUTE_ENABLE_LIVE=true`. Role names describe routing intent. Inspect configured model IDs before drawing capability comparisons.

To package the read-only app, use `docker build -t neuroroute-v2 .` and `docker run --rm -p 127.0.0.1:8000:8000 neuroroute-v2`. On a hosted read-only instance, set `NEUROROUTE_PUBLIC_HOSTS` to the comma-separated hostnames the proxy forwards and keep live mode off. The image build excludes local credentials.

## Original Streamlit project

NeuroRoute routes a prompt through a validated execution plan. It can call Gemini, calculate an exact arithmetic result, retrieve evidence from local documents, or request a separate model review. The Streamlit dashboard shows the route that ran, why each node was selected, and what the provider reported.

## Problem and approach

A fixed inference pipeline spends the same model tier on every request. A short factual question, a calculation, and an answer based on a handbook have different needs. NeuroRoute uses a local complexity assessment to select computational steps, then checks the answer and escalates when the plan and budget allow it.

The application exposes five views. Overview summarizes observed executions. AI Playground runs prompts and shows evidence. Execution Graph displays real node outcomes and dependencies. Analytics plots recorded metrics and exports a CSV. Benchmark compares identical prompts across fixed and adaptive pipelines and loads the published results without Gemini credentials.

## System architecture

```mermaid
flowchart TD
    U[User prompt] --> A[Local complexity analyser]
    A --> P[Validated dynamic execution plan]
    P --> E[Execution engine]
    subgraph Nodes[Plan-selected nodes]
      T[Calculator]
      R[Local retrieval]
      F[Fast Gemini role]
      M[Advanced Gemini role]
      V[Verifier Gemini role]
    end
    E -.->|scheduled dependencies| T & R & F & M & V
    T & R & F & M & V -.->|outputs and errors| E
    E --> C[Heuristic or verifier confidence]
    C --> G{Eligible escalation below threshold and within limits?}
    G -->|Yes, planned advanced refinement| E
    G -->|No, return available answer and any warnings| O[Final response]
    E --> Z[Execution traces and metrics]
    O --> Z
    L[Defaults: threshold 0.70, 3 model attempts, 1 escalation] -.-> E
```

[Standalone architecture diagram](docs/architecture.svg) · [Technical notes](docs/TECHNICAL_NOTES.md)

### Complexity assessment and planning

The analyser makes no model call. It uses a base score of 5 plus capped signals for length, structure, reasoning, task type, math, retrieval, ambiguity, risk, constraints, and dependencies. The total is capped at 100. Scores below 30 are **SIMPLE**, 30–59 are **MEDIUM**, and 60–100 are **COMPLEX**. The assessment includes each signal, detected requirements, and explanations.

A typed plan defines node IDs, dependency order, conditions, and execution limits. Simple and medium prompts start with the Fast role. Complex prompts start with Advanced. Tools precede the answer when needed, and a verifier can review an answer when the assessment and call budget permit it. A medium plan can include a conditional Advanced refinement. Failed dependencies block downstream nodes, and every model attempt, including a verifier call or failure, consumes the budget.

### Computational tools

- **Calculator** parses bounded numeric expressions into a restricted Python AST and evaluates allowed operations with decimal arithmetic. It checks expression length, depth, exponents, and result magnitude.
- **Local retrieval** chunks the bundled TXT and Markdown files, ranks passages by IDF-weighted lexical overlap, and passes the text and chunk IDs to Gemini as evidence. The sample files are fictional.

### Confidence and escalation

Local confidence checks relevancy, requested format, stated uncertainty, and agreement with available tool outputs. A planned verifier call returns validated structured results. Eligible escalation uses the confidence source configured on that node and includes the previous answer and issues. The default threshold is **0.70**, with at most **three model attempts** and **one escalation**. The interface labels the confidence method and warns when the final answer remains below threshold.

The three Gemini roles are configurable. The verified run used `gemini-3.5-flash-lite`, `gemini-3-flash-preview`, and `gemini-3.1-flash-lite` for Fast, Advanced, and Verifier. The role names describe where the planner uses each model. Their comparative capability was outside the benchmark's scope.

## Real benchmark results

| Measurement | Fixed | Adaptive |
|---|---:|---:|
| Completed executions | 12/12 | 12/12 |
| Mean latency | 6.41 s | 4.83 s |
| Median latency | 6.63 s | 1.66 s |
| Model calls, attempted / successful | 12 / 12 | 16 / 15 |
| Provider-reported tokens across all attempts | 12,679 | 11,808 |
| Objective checks passed | 5/6 | 6/6 |
| Estimated monetary cost | Unavailable | Unavailable |

The adaptive pipeline recorded **24.7% lower mean latency** across the 12 completed pairs. The two retrieval prompts drove the difference. Non-retrieval means were 5.58 s fixed and 5.61 s adaptive, and both complex prompts ran longer on the adaptive route.

Adaptive used **22.1% fewer reported tokens across the 11 pairs with complete token totals** (8,991 vs 11,546). One verifier API error required resume. Its attempt and latency remain in the evidence, and its missing token usage prevents a matched token comparison for that prompt. The default benchmark triggered no escalation. A separate Phase 3 run used a 0.90 threshold and verified one live escalation.

### Methodology

Both pipelines start with the same predefined prompts. Fixed calls the configured Advanced role directly. Adaptive uses the complete routing pipeline, with calculator and local evidence where planned. The runner varies pipeline order, persists each attempt, and checks compatible settings before resuming. The fixed pipeline had no local document access. It passed one of two document fact checks, and adaptive passed both with citations.

Exact checks cover six answers. The other six are available for human review with a rubric. Confidence estimates are uncalibrated and kept separate from correctness scores. No pricing was configured. This small run provides preliminary pipeline measurements and does not establish statistical significance, model rankings, or monetary savings.

[Benchmark analysis and raw evidence](evidence/phase5/README.md)

## Application screenshots

The [screenshot checklist](docs/screenshots/README.md) lists the exact views and filenames for submission. The [demo guide](docs/DEMO.md) covers the live and no-key flows.

## Technology and repository layout

Python 3.11+, Streamlit, the Google Gen AI SDK, Pydantic, pandas, python-dotenv, and pytest. The application was verified with Python 3.12 and Streamlit 1.68.

| Path | Responsibility |
|---|---|
| `app.py`, `dashboard.py`, `benchmark_view.py` | Streamlit screens, graph rendering, and presentation |
| `core/` | Assessment, planning, execution, confidence, Gemini, and metrics |
| `tools/`, `knowledge_base/` | Bounded calculator, lexical retrieval, and fictional documents |
| `benchmarks/`, `evidence/phase5/` | Runner, dataset, analysis, and publishable live evidence |
| `scripts/`, `tests/`, `docs/` | Smoke checks, tests, and submission materials |

## Installation and launch

```powershell
git clone https://github.com/LakshayChakravarti/NeuroRoute.git
cd NeuroRoute
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux, use `.venv/bin/python` and `cp .env.example .env`. Open the local URL printed by Streamlit. The Benchmark screen displays the published run immediately. For live inference, set `GEMINI_API_KEY` in the ignored `.env` file or process environment and optionally configure the three model IDs from the example. Leaving those fields blank permits provider discovery.

[Streamlit Community Cloud deployment and secret configuration](docs/DEPLOYMENT.md)

### Reproduce and test

With Gemini configured and the virtual environment active:

```text
python -m benchmarks.runner --mode quick
python -m benchmarks.runner --mode full --resume <run-uuid>
python -m pytest -q
```

Quick runs five prompts across the dataset categories. Full runs all twelve and can extend a compatible quick run. Use the printed UUID to resume. The runner stores attempt data and manifests under the ignored `.local/benchmark/` directory. Automated tests use mocked providers for deterministic coverage.

## Engineering trade-offs and future work

Rule-based scoring is fast to evaluate and easy to inspect. It can miss implicit intent, symbolic math, and document references. Retrieval is local and lexical. Optional verification can add substantial latency, and model availability depends on the account and quota. The public read-only configuration protects the operator's Gemini quota. Future work includes semantic retrieval, broader quality evaluations with repeated trials, calibrated routing signals, and per-user quotas for a shared live deployment.

[Demo guide](docs/DEMO.md) · [Submission copy](docs/SUBMISSION.md) · [Interview notes](docs/TECHNICAL_NOTES.md)
