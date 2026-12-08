# PROJECT CONTEXT: NEUROROUTE
## Adaptive AI Inference Orchestrator
### AI Engineering Hackathon + Hiring Evaluation Submission

You are my primary AI software engineer. We need to build and submit this project TODAY. We have approximately 3–6 hours remaining.

I want you to take an execution-first approach. Don't spend time discussing possibilities, overengineering architecture or generating unnecessary documentation before we have a working application.

Your job is to help me build a technically credible, functional and demonstrable project as quickly as possible.

---

# 1. PROJECT OVERVIEW

Project name: NeuroRoute

Project title: An Adaptive AI Inference Orchestrator That Optimizes Intelligence, Latency and Computational Cost.

NeuroRoute is an intelligent AI orchestration system that dynamically determines how an incoming user request should be processed.

Instead of sending every request through the same LLM and fixed pipeline, NeuroRoute analyses each input and dynamically decides:

- Which model should handle the request?
- How complex is the task?
- Is external retrieval required?
- Should a calculator or another tool be invoked?
- Does the response need independent verification?
- Is escalation to a stronger model necessary?
- When should execution terminate?
- What are the associated latency and estimated computational costs?

The objective is to optimize three dimensions:

1. Response quality/intelligence.
2. Inference latency.
3. Computational cost.

This should be a genuine adaptive inference system, NOT merely a chatbot with a model selector or a dashboard simulating AI routing.

---

# 2. PROBLEM STATEMENT

Traditional AI applications often use fixed inference pipelines:

User Input → LLM → Response

This creates inefficiencies:

- Simple tasks consume unnecessarily expensive computational resources.
- Complex tasks may receive insufficient reasoning or verification.
- Model selection is often static.
- There is limited visibility into why a model was selected.
- There is limited measurement of latency, cost and response quality.

NeuroRoute aims to solve this through dynamic inference orchestration.

---

# 3. CORE ARCHITECTURE

The intended workflow:

User Input
    ↓
Complexity Analyser
    ↓
Dynamic Execution Planner
    ↓
Execution Engine
    ↓
Confidence Evaluator
    ↓
Conditional Escalation
    ↓
Final Response + Execution Analytics

Supported computational components:

- FAST_MODEL
- ADVANCED_MODEL
- VERIFIER
- CALCULATOR
- RETRIEVAL

The system should dynamically construct a validated execution plan based on the input.

The generated plan must control the actual execution engine. A graph that merely looks dynamic but does not control execution is unacceptable.

---

# 4. TECHNOLOGY STACK

Keep the stack minimal because of the deadline.

Preferred stack:

- Python 3.11+
- Streamlit for the complete application interface
- Google Gemini API for model inference
- google-genai SDK
- python-dotenv for environment configuration
- Pydantic for structured data validation
- pandas for benchmark analysis
- pytest for testing
- JSON/CSV for lightweight persistence

Do NOT introduce a separate Next.js frontend and FastAPI backend.

Do NOT add Docker, Redis, Celery, Neo4j, LangGraph, authentication, complex databases or unnecessary infrastructure.

Use the simplest implementation that satisfies the technical requirements.

---

# 5. AI PROVIDER

I have access to a working Gemini API key.

Use the official Google Gen AI Python SDK.

Read the API key through the GEMINI_API_KEY environment variable.

Support configurable model IDs for:

- Fast model
- Advanced model
- Verifier model

Do not assume model IDs are available. Check available models or allow configuration.

If different models are available, actually invoke them separately.

If separate model tiers are unavailable, disclose the limitation and implement the best genuine alternative possible.

Record the actual model ID used for every invocation.

Handle:
- Invalid API keys
- Rate limits
- Quota exhaustion
- API errors
- Timeouts
- Model unavailability

Never hardcode credentials or expose them in logs or the interface.

IMPORTANT: Codex is the coding assistant. Gemini is the AI provider used by the NeuroRoute application. Do not confuse ChatGPT Plus access with OpenAI API access.

---

# 6. FUNCTIONAL REQUIREMENTS

## A. Complexity Analyser

Implement a complexity assessment module.

Consider:
- Reasoning requirements
- Prompt length
- Ambiguity
- Mathematical requirements
- Need for retrieval
- Task risk
- Task type

Return a structured assessment containing:

- Complexity score
- Complexity category
- Identified requirements
- Reasons behind the assessment

Do not rely solely on simple keyword matching.

## B. Dynamic Execution Planner

Generate an execution plan based on the complexity assessment.

Possible nodes:

- FAST_MODEL
- ADVANCED_MODEL
- VERIFIER
- CALCULATOR
- RETRIEVAL

Each plan should include:
- Selected nodes
- Execution order
- Reason for each selection
- Conditions for escalation
- Maximum execution limits

Simple tasks should not unnecessarily invoke every component.

## C. Model Provider

Implement real Gemini inference calls.

Support configurable model roles and structured inputs/outputs.

Record:
- Model ID
- Execution latency
- Usage metadata when available
- Errors

Do not fake successful model invocations.

## D. Execution Engine

Execute the generated plan.

Support:
- Model calls
- Calculator tool
- Basic local document retrieval
- Node-level execution traces
- Success/failure/skipped states
- Execution time
- Error handling

## E. Confidence Evaluator

Assess:
- Relevance
- Completeness
- Consistency
- Responsiveness to the original task

Return:
- Confidence estimate
- Evaluation explanation
- Escalation decision

Use an actual verifier model where configured.

Distinguish heuristic confidence from verifier-model assessment.

Never request or expose hidden chain-of-thought.

## F. Escalation Controller

If the answer does not meet the configured confidence threshold:

- Escalate to the advanced model or verifier where available.
- Record the escalation.
- Enforce a maximum escalation limit.
- Prevent infinite execution loops.

## G. Metrics Collector

Record:

- Total latency
- Individual node latency
- Actual model calls
- Model IDs
- Token usage when reported by the provider
- Escalation count
- Selected execution path
- Estimated cost when pricing is configured

Clearly distinguish provider-reported usage from estimates.

Never invent token counts, costs or performance improvements.

---

# 7. STREAMLIT APPLICATION

Build a professional, modern dark-themed dashboard.

The application should contain:

1. Overview
2. AI Playground
3. Execution Graph
4. Analytics
5. Benchmark

### Overview
Show real aggregated execution metrics when available.

### AI Playground
- Prompt input.
- Run button.
- Complexity assessment.
- Generated execution plan.
- Actual AI-generated response.
- Confidence assessment.

### Execution Graph
Visualize the actual execution plan and its execution status.

Show:
- Executed nodes.
- Skipped nodes.
- Failed nodes.
- Escalation paths.

Use a lightweight visualization approach. Do not waste time implementing complicated graph infrastructure.

### Analytics
Show:
- Latency.
- Model calls.
- Confidence.
- Escalation count.
- Token usage when available.
- Estimated cost when configured.

### Benchmark
Show fixed versus adaptive pipeline results.

The interface must be functional. Do not create placeholder charts or fake metrics.

---

# 8. BENCHMARKING — VERY IMPORTANT

This is one of the most important parts of the project because it provides evidence that adaptive routing is useful.

Implement a reproducible benchmark with approximately 10–15 prompts covering:

- Simple tasks.
- Medium-complexity tasks.
- Complex reasoning tasks.
- Mathematical tasks.
- Tasks that may benefit from retrieval or verification.

Compare two approaches.

### Approach A: Fixed Pipeline

Always use the configured advanced model.

### Approach B: Adaptive Pipeline

Use the NeuroRoute complexity analyser, planner, execution engine and escalation logic.

Use exactly the same prompts for both approaches.

Measure:

- Total latency.
- Model calls.
- Escalation rate.
- Token usage when available.
- Estimated cost when configured.
- Human-reviewable output quality.

Export results as CSV.

Show the comparison in the dashboard.

Do not claim adaptive routing is superior unless actual measurements support the claim.

If adaptive routing reduces cost but slightly affects quality, report that trade-off honestly.

The benchmark must use actual model executions, not fabricated sample values.

---

# 9. EXPECTED PROJECT STRUCTURE

Use a modular but minimal architecture.

Suggested structure:

neuroroute/
    app.py
    requirements.txt
    .env.example
    .gitignore
    README.md
    AGENTS.md

    core/
        complexity.py
        planner.py
        executor.py
        evaluator.py
        providers.py
        metrics.py

    tools/
        calculator.py
        retrieval.py

    benchmarks/
        dataset.py
        runner.py

    tests/
        test_complexity.py
        test_planner.py
        test_calculator.py
        test_metrics.py

Adapt this structure if a simpler arrangement is more practical.

---

# 10. DELIVERABLES

The final submission must contain:

1. Functional NeuroRoute application.
2. Working Gemini integration.
3. Complexity analyser.
4. Dynamic execution planner.
5. Execution engine.
6. Confidence evaluation.
7. Conditional escalation.
8. At least three genuinely executed computational components where provider availability permits.
9. Execution graph visualization.
10. Latency and cost tracking.
11. Fixed-versus-adaptive benchmark.
12. Exportable benchmark CSV.
13. README.md.
14. requirements.txt.
15. .env.example.
16. .gitignore.
17. Architecture diagram.
18. Basic automated tests.
19. Screenshots of the working application.
20. Short demo instructions.

---

# 11. DEVELOPMENT STRATEGY — CRITICAL

We have approximately 3–6 hours.

Prioritize in this exact order:

PHASE 1: Foundation and Gemini integration.
PHASE 2: Complexity analyser and dynamic execution planner.
PHASE 3: Actual execution engine and escalation.
PHASE 4: Working Streamlit dashboard.
PHASE 5: Fixed-versus-adaptive benchmark.
PHASE 6: Testing, bug fixing and submission preparation.

Do not start with elaborate frontend development.

Do not spend time on unnecessary architecture documentation before the application works.

Do not create placeholders and claim features are implemented.

Do not ask me to manually create dozens of files if you can create them directly.

Use the repository and terminal to implement, run and test the project.

Keep changes small and verifiable.

After each major phase:
- Run the application or relevant tests.
- Fix errors before proceeding.
- Report what genuinely works.
- Report incomplete functionality.
- Tell me the next action.

If a feature threatens the deadline, implement a simpler honest version or cut it.

---

# 12. GIT AND CODING SAFETY

Inspect the repository before modifying anything.

Use Git to preserve working milestones.

Do not overwrite working files unnecessarily.

Do not commit:
- .env
- API keys
- Credentials
- Temporary sensitive files

Make commits after meaningful working milestones.

Keep AGENTS.md updated with the architecture, current implementation status and important commands so development can continue in another coding tool if necessary.

---

# 13. SUCCESS CRITERIA

A successful submission should allow someone to:

1. Open NeuroRoute.
2. Enter a natural-language prompt.
3. See its complexity assessment.
4. See the dynamically generated execution plan.
5. Observe actual model/tool execution.
6. See confidence evaluation.
7. Observe escalation when necessary.
8. Receive the final response.
9. Inspect execution metrics.
10. Run the benchmark and compare fixed versus adaptive inference.

The application must be demonstrably functional.

A beautiful interface with simulated execution is NOT a successful submission.

---

# 14. FIRST ACTION

Start by inspecting the current repository and available environment.

Determine whether the project already exists or needs initialization.

Then:
1. Prepare the minimal project structure.
2. Install or verify dependencies.
3. Configure Gemini securely.
4. Make one actual Gemini API call.
5. Verify that it succeeds.

Do not build the complete dashboard before verifying the AI provider.

Do not spend time asking me questions that can be resolved by inspecting the environment.

Take initiative, implement directly, and prioritize getting a working submission completed today.