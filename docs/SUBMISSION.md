# NeuroRoute: Adaptive AI Inference Orchestrator

**One line:** NeuroRoute builds and executes a bounded Gemini inference plan based on prompt complexity, tool needs, and confidence.

- **Repository** [LakshayChakravarti/NeuroRoute](https://github.com/LakshayChakravarti/NeuroRoute)
- **Demo video** [Add the recorded demo URL]
- **Deployment URL** [Add the verified Streamlit URL]

## 50-word abstract

NeuroRoute plans an inference path for each prompt. It assesses complexity locally, routes across Gemini roles, and adds safe arithmetic, document retrieval, or verification when needed. Its dashboard exposes each decision and measured outcome. A reproducible benchmark compares fixed and adaptive execution on twelve prompt pairs with published evidence artifacts.

## 150-word description

NeuroRoute addresses the mismatch between a fixed inference pipeline and requests with different computational needs. A simple factual question, exact arithmetic, and a query about a local document each benefit from different execution steps. The system scores complexity locally and builds a validated plan with model roles, dependencies, conditions, and execution budgets.

The executor calls Gemini and invokes bounded arithmetic or local lexical retrieval as the plan requires. It records model identifiers, token usage when reported, timing, and errors. Local checks and a structured verifier provide confidence signals, and the plan can schedule a bounded refinement. Streamlit exposes the execution graph, evidence, and comparisons.

In twelve paired trials, mean latency fell from 6.41 to 4.83 seconds, driven by retrieval prompts. Both complex adaptive runs took longer, and adaptive attempted more model calls. The benchmark retains failed attempts and reports objective checks separately from confidence, with pricing unavailable for this run.

## 300-word detailed description

In a fixed inference pipeline, every prompt uses the same model role and call sequence. That design overlooks the difference between a factual question, a calculation, and a request that depends on an internal document. Choosing a different route can improve evidence access or reduce latency, but it adds decisions that need to be visible and measurable.

NeuroRoute uses a deterministic complexity analyser to identify task signals such as reasoning, arithmetic, constraints, and evidence needs. A Pydantic planner builds a validated execution graph with dependencies, conditions, and budgets. The executor follows that graph and invokes Gemini, a restricted decimal calculator, or Markdown and text retrieval. Tool outputs enter the model context, and retrieval passages carry source identifiers. Confidence comes from local checks or a structured verifier response. A conditional refinement can run within limits, and failures remain visible in traces.

The Streamlit dashboard presents the actual plan, execution graph, confidence, and analytics. The resumable benchmark sends identical prompts through a fixed advanced model path and through adaptive execution. Python, the Google Gen AI SDK, Pydantic, pandas, and pytest support the implementation and verification. The dataset includes fictional document questions and open responses with a human review rubric.

The live benchmark completed twelve paired prompts. Fixed and adaptive mean latencies were 6.41 and 4.83 seconds. Adaptive attempted sixteen model calls versus twelve for fixed, including one failed verifier attempt recovered on resume. Retrieval drove the latency difference. Both complex prompts ran longer adaptively. Objective checks passed five of six fixed responses and six of six adaptive responses. The fixed path could not access the local evidence. Monetary cost was unavailable.

Future work includes repeated trials, broader human grading, semantic retrieval, calibrated confidence, and quotas for shared deployments. The evidence supports a preliminary comparison of complete pipelines on this dataset and configuration.

## Submission checklist

- Review the [benchmark evidence](../evidence/phase5/README.md) and use the measured figures above.
- Record the [guided demo](DEMO.md), then upload it to the hackathon's accepted host and verify the viewing permissions.
- Follow the [deployment guide](DEPLOYMENT.md) if a hosted demo is required, then verify the URL and CSV download.
- Replace both URL placeholders and submit the links, description and evidence through the hackathon portal.

## V2 submission addendum

NeuroRoute V2 adds a React workspace and a FastAPI adapter over the existing orchestration engine. The workspace streams live Playground events, graphs actual and planned paths, compares routing policies without model usage, and steps through benchmark-backed executions. The read-only demo can run through a single FastAPI process. Arena supports a live fixed-versus-adaptive pair and a recorded arithmetic comparison.

Use the published benchmark as evidence for the original balanced configuration. V2 policy comparisons show planned behavior. Those policies have yet to be independently benchmarked. Gemini quota blocked verification of a successful live Arena pair. Monetary cost reduction remains unestablished.

Before submitting, capture the read-only walkthrough, link the V2 branch, and verify any hosted URL you include.
