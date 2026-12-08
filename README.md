# NeuroRoute

**Think smarter. Compute selectively.**

**Adaptive AI Inference Orchestration & Observability**

**[Open the live app](https://neuroroute-wea1.onrender.com) · [Watch the demo video](https://drive.google.com/file/d/11fehi6LxA4RS7p6XH3We4-qTJIcxtzAd/view?usp=drive_link)**

NeuroRoute turns a prompt into a validated compute plan. It assigns Gemini model roles, runs bounded arithmetic or local document retrieval when needed, and decides whether an answer warrants verification or refinement. Its React workspace lets you inspect why each step was selected and what actually happened.

![Release](https://img.shields.io/badge/release-v2.0-5530a5) ![Stack](https://img.shields.io/badge/stack-React_·_FastAPI-17635b) ![Verified tests](https://img.shields.io/badge/verified-130_Python_tests-426600)

![NeuroRoute V2 Overview showing the routing illustration and published benchmark section](docs/screenshots/overview.png)

*Overview of the read-only inference workspace.*

[Getting started](#getting-started) · [Demo](#demonstration) · [Showcase](#product-showcase) · [Architecture](#architecture) · [Policies](#routing-strategies) · [Benchmark](#published-benchmark) · [Engineering](#engineering-and-security) · [Deployment](#deployment)

## The problem

A fixed inference path is easy to operate, but can spend the same model resources on a fact lookup and a multi-step analysis. It can also leave hard requests without the retrieval, exact computation, or review they need. When routing is opaque, users have little control over the trade-off between latency, model usage, and refinement.

## The solution

A deterministic analyser scores structural and lexical signals including reasoning, ambiguity, risk, arithmetic, evidence needs, and constraints. The planner turns those signals and the selected policy into a validated dependency graph. The executor follows that graph, records completed, failed, and skipped steps, and evaluates confidence before any permitted refinement. This lets NeuroRoute allocate compute and expose its decisions at each execution boundary.

| Capability | Why it matters |
|---|---|
| Explainable adaptive inference | Scores, routing reasons, model roles, and tool dependencies show why the plan takes a particular path. |
| Real-time execution streaming | NDJSON events expose actual node transitions and errors while the request runs. |
| Interactive execution graph | React Flow lets users inspect dependencies, confidence gates, and observed node outcomes. |
| Four routing policies | Backend presets change verification, refinement, confidence thresholds, and call budgets. |
| Inference Arena | Runs a fixed Advanced-role baseline followed by the adaptive route on the same input. A recorded arithmetic pair is available offline from Gemini. |
| Zero-API Route Preview | Compares four plans for one prompt without running tools or reaching Gemini. |
| Recorded Execution Replay | Steps through published node order and reveals the recorded answer and totals. |
| Quota-resilient operation | Read-only mode keeps preview, replay, Arena evidence, and benchmarks available without a key. |
| Comparative evidence | A published CSV and manifest make the original paired experiment auditable, including its failed attempt. |
| Neobrutalist React workspace | Color, hierarchy, and distinct node states make the composer, graph, and evidence easier to scan. |

## Product showcase

### Playground

![Prompt composer with three model roles, a confidence slider, and four routing policy cards](docs/screenshots/playground.png)

*Set a policy and threshold, then run a local live request or preview the plan without spending Gemini quota.*

### Analytics

![Aggregate latency and token charts for three local demo runs](docs/screenshots/analytics.png)

*These three local demo executions illustrate Analytics. A fresh workspace starts with no local history.*

### Benchmark

![Published fixed and adaptive benchmark table with twelve completed pairs and comparison charts](docs/screenshots/benchmark.png)

*The published results include both pipeline summaries and attempt-level evidence.*

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript workspace"] --> API["FastAPI"]
    API -->|Preview or live request| Analyse["Local complexity analyser"]
    Analyse --> Plan["Validated execution planner"]
    Plan -->|Preview only| Preview["Policy comparison and planned graph"]
    Preview --> UI
    Plan -->|Live plan| Engine["Execution engine"]
    Engine --> Roles["Gemini · Fast, Advanced, Verifier"]
    Engine --> Tools["Bounded calculator and local TXT / Markdown retrieval"]
    Roles --> Confidence["Confidence evaluation"]
    Tools --> Confidence
    Confidence -->|Below threshold and budget permits| Refine["Conditional escalation"]
    Refine --> Result["Final answer, metrics and execution trace"]
    Confidence -->|Finalize| Result
    Engine -->|Node lifecycle events| Stream["FastAPI NDJSON stream"]
    Result --> Stream
    Stream --> UI
    Evidence["Published benchmark CSV and manifest"] --> API
    API -->|Published comparisons and replay catalog| UI
    V1["Streamlit fallback"] --> Analyse
    Evidence --> V1
```

### Execution paths

| Prompt type | Representative path |
|---|---|
| Simple fact | Analyse prompt → Fast model |
| Arithmetic | Analyse prompt → Calculator → Fast model |
| Local document | Analyse prompt → Retrieval → selected model |
| Complex reasoning | Analyse prompt → Advanced model → Verifier when planned |
| Conditional refinement | Initial answer → confidence evaluation → Advanced refinement when the plan permits it |

The exact path depends on prompt signals, dependencies, and policy. A preview displays planned operations. A live graph overlays node statuses, model IDs, timing, and usage as the engine reports them. Replay uses published attempt order and run totals. Its source does not contain per-node timing or tool outputs, and the published run recorded zero escalations. Model roles describe responsibilities. Their configured IDs can vary with Gemini access.

## Routing strategies

| Policy | Priority | Max model attempts | Default threshold | Verification | Escalation |
|---|---|---:|---:|---|---|
| Speed First | Prefer the Fast role for low-risk requests where applicable | 2 | 0.70 | When assessment calls for it and budget allows | Disabled |
| Balanced | Preserve default routing trade-offs | 3 | 0.70 | When assessment calls for it and budget allows | At most one conditional refinement for medium tasks |
| Quality First | Allocate more of the budget to review | 3 | 0.90 | Medium or complex tasks, plus assessment requirements | At most one conditional refinement for medium tasks |
| Budget First | Cap model usage at one attempt | 1 | 0.70 | Unavailable within the one-attempt budget | Disabled |

These presets are enforced by the backend. Failed calls and verifier calls consume budget. Verification takes precedence when the plan cannot fit both review and refinement. The submitted Playground threshold applies to the selected policy. Preview alternatives use their own defaults. Confidence is a heuristic or structured model judgment and has no empirical calibration.

## Published benchmark

The original balanced configuration completed **12 paired prompts**. The fixed baseline made one direct request to the configured Advanced role. The adaptive route could select tools, model roles, and review.

| Measure | Fixed | Adaptive |
|---|---:|---:|
| Completed executions | 12/12 | 12/12 |
| Mean latency | 6.41 s | 4.83 s |
| Median latency | 6.63 s | 1.66 s |
| Attempted model calls | 12 | 16 |
| Successful model calls | 12 | 15 |
| Provider-reported tokens across recorded attempts | 12,679 | 11,808 |
| Objective checks passed | 5/6 | 6/6 |

Adaptive mean latency was **24.7% lower** across 12 pairs and median latency was **about 75% lower**. Across the **11 pairs with complete comparable token usage**, adaptive reported **22.1% fewer tokens**.

[CSV](evidence/phase5/results.csv) · [Summary](evidence/phase5/summary.json) · [Run manifest](evidence/phase5/runs/80981cc6-8b28-4fc0-bb1f-f297d92e4dfd.json) · [Methodology](evidence/phase5/README.md)

### Methodology and limitations

- This was one small experimental run. Retrieval drove the overall mean difference. Across ten non-retrieval prompts, mean latency was **5.58 s fixed** and **5.61 s adaptive**. Both complex prompts took longer with adaptive inference.
- The fixed baseline lacked local document retrieval, so the results compare complete pipelines with different tool access. Objective checks covered six cases per pipeline.
- Adaptive attempted more model calls. One adaptive verifier request failed, and the benchmark later resumed that case successfully. The failed attempt contributes time and a call, and the affected pair is excluded from the comparable token calculation.
- These results apply to the original balanced configuration. V2 policies have yet to be benchmarked against one another. Gemini quota errors prevented verification of a successful live V2 Arena pair. The experiment did not establish monetary savings.

## Technology and repository

| Area | Implementation |
|---|---|
| Frontend | React, TypeScript, Vite, Framer Motion |
| Backend | Python, FastAPI, Pydantic, Uvicorn |
| AI integration | Google Gen AI SDK with configurable Gemini role IDs |
| Computational tools | Bounded Python AST and Decimal calculator, lexical retrieval over local TXT and Markdown |
| Visualization | React Flow, Recharts, Streamlit with pandas for the V1 fallback |
| Testing and deployment | pytest and HTTPX, Vite production build, multi-stage Docker packaging |

```text
api/                 FastAPI adapter, event streaming, Arena, and static serving
core/                Complexity assessment, planning, execution, confidence, metrics
tools/               Calculator and local document retrieval
frontend/            React workspace and production build configuration
knowledge_base/      Fictional sample documents
benchmarks/          Dataset, runner, and summary calculations
evidence/phase5/     Published benchmark artifacts
tests/               Planner, executor, tool, provider, dashboard, and API coverage
scripts/             Gemini and pipeline smoke checks
docs/                Demo, deployment, technical notes, and screenshots
app.py               Original Streamlit entry point
Dockerfile           Multi-stage packaging for the V2 single-server app
```

## Getting started

Use Python 3.12, Node.js 22, npm, and Git. Start in **read-only mode** for the walkthrough. It needs no Gemini key.

### Windows PowerShell

```powershell
git clone https://github.com/LakshayChakravarti/NeuroRoute.git
cd NeuroRoute
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-v2.txt
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
$env:NEUROROUTE_V2_LIVE = "0"
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

### Linux and macOS

```bash
git clone https://github.com/LakshayChakravarti/NeuroRoute.git
cd NeuroRoute
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-v2.txt
npm ci --prefix frontend
npm run build --prefix frontend
NEUROROUTE_V2_LIVE=0 .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open **http://127.0.0.1:8000**. FastAPI serves the built frontend, static assets, and same-origin API.

| Mode | How to start |
|---|---|
| Local live Gemini | Copy [`.env.example`](.env.example) to ignored `.env`, set `GEMINI_API_KEY`, and keep `NEUROROUTE_ENABLE_LIVE=true`. Restart Uvicorn with `NEUROROUTE_V2_LIVE=1` in its process environment. Optional role IDs and timeout are in the template. |
| Frontend development | Start Uvicorn on port 8000. In a second terminal run `npm run dev --prefix frontend` and open **http://127.0.0.1:5173**. Vite proxies the API. |
| Original Streamlit app | Run `python -m streamlit run app.py` with the project virtual environment. Use the [V1 stable tree](https://github.com/LakshayChakravarti/NeuroRoute/tree/v1.0-stable) for the original checkpoint. |

## Demonstration

1. Open **Overview**, then **Playground**. Enter `Calculate (18 + 6) * 3.`
2. Choose **Preview Route**, compare the four policies, and open **Inspect planned graph**.
3. Try `Compare rail and road freight for a small warehouse.` Inspect the policy and threshold effects. A conditional node in the graph is a plan, and no answer has been generated.
4. Open **Recorded Replay** under Execution Graph. Step through arithmetic or local retrieval to reveal the published answer and measured totals.
5. Open **Recorded Arena** at `/#recorded-arena`, then **Benchmark** for the paired evidence and its qualifications.

For a timed walkthrough and narration, see [Demo guide](docs/DEMO.md).

## Engineering and security

- **130 Python tests passed** in the V2 release check. Run `python -m pytest -q` in the project virtual environment and `npm run build --prefix frontend` for TypeScript and the production bundle.
- Pydantic validates plan dependencies, confidence conditions, and budgets. Mocked provider tests cover error paths and quota handling. Production verification exercised served assets and the read-only API.
- Earlier Gemini smoke checks verified real model discovery and inference, and a V2 Playground run verified live NDJSON streaming. Release verification made no Gemini calls.
- Credentials stay server-side and private environment files and runtime data are ignored by Git. Live V2 requests are loopback-only by default. Hosted live inference requires a separate opt-in, an approved HTTPS origin, and a shared request budget. The calculator restricts AST operations and operand sizes. Provider errors are sanitized, and the quota state gives users a read-only path forward.
- The original Streamlit entry point and published evidence remain available. See [Technical notes](docs/TECHNICAL_NOTES.md).

## Deployment

The local FastAPI production build is verified. The [deployment guide](docs/DEPLOYMENT.md) covers the Dockerfile, hosted live opt-in on Render, and the Streamlit fallback. Docker image building remains unverified in the local workspace.

## Future scope

Potential extensions include multi-provider routing, context-aware caching, user-managed knowledge bases, data-driven policy tuning, larger reproducible benchmarks, and monetary budgets.

## Author and project

**Lakshay Chakravarti** · [GitHub profile](https://github.com/LakshayChakravarti) · [Repository](https://github.com/LakshayChakravarti/NeuroRoute)

The repository currently has no license file. See [Submission materials](docs/SUBMISSION.md) for the project summary and outstanding submission fields.
