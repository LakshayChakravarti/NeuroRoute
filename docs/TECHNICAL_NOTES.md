# Technical interview notes

## Design decisions

- **Adaptive inference.** A pipeline can change its compute path when it needs external evidence, exact arithmetic, or a second review. These steps carry different latency and token costs.
- **Local complexity assessment.** Capped lexical and structural signals give the planner low-overhead, explainable inputs. The score is a routing heuristic. Implicit goals and unsupported phrasing can escape detection.
- **Validated plans.** The plan enforces consecutive unique node IDs and order, earlier dependencies, valid confidence sources, and budget consistency. The executor traverses the plan once and calls its execution gate with successful dependencies, observed confidence, attempts and escalations.
- **Calculator and retrieval.** The calculator permits decimal literals and a small set of arithmetic AST nodes. Length, operator count, depth, magnitude and exponent limits bound work. Retrieval splits local Markdown and TXT into passages of up to 120 words and ranks weighted term overlap. Retrieved text is passed as evidence with chunk IDs.
- **Confidence.** Local checks reward observable alignment and identify weak format, uncertainty, or tool disagreement. A planned Gemini verifier supplies structured JSON with a score, explanation, and issues. The schema is validated and an invalid verifier response blocks a refinement that depends on it. Neither method is calibrated.
- **Termination.** There are finitely many nodes. Failed dependencies block descendants, call attempts consume budget, and an eligible escalation requires confidence strictly below threshold. A low final score leaves an explicit warning.
- **Measurement.** Per-node and pipeline latency use a monotonic clock. UTC timestamps identify records. Usage fields come from Gemini and can be missing. Cost pricing is optional and keyed by actual model ID. The benchmark retains failed and resumed attempts.
- **Scaling.** A production service could move execution into a worker queue, add per-user quotas and concurrency control, and write structured traces to a durable store. It would need model availability policies, data governance, larger paired trials, and confidence calibration before using scores for higher-stakes routing.

## Interview questions

**How do you know the graph is real?**

The executor consumes the same validated plan the graph uses. The graph overlays node traces keyed by node ID and displays executed, skipped, and failed states with recorded model IDs.

**Why prefer a local classifier here?**

It avoids an extra model call on every prompt. It yields deterministic signals and clear routing reasons while accepting a narrower understanding of ambiguous or unusual requests.

**How would you verify that the Advanced model is stronger?**

Run a separate controlled comparison with the same inputs, tools and output settings, a larger dataset, repeated trials, and blinded evaluation. The current evidence compares complete pipelines.

**Why compare matched pairs?**

The fixed and adaptive runs start with the same prompt, reducing differences from case mix. A percentage uses completed pairs and, for tokens, complete reported usage on both sides.

**What did the measured run show?**

Adaptive averaged 4.83 s versus 6.41 s in 12 paired cases. Local retrieval accounted for the mean difference, both complex cases got slower, and adaptive attempted four extra model calls. For the 11 pairs with complete token usage, adaptive reported 22.1% fewer tokens. Cost remained unavailable.

**How does a failure affect the result?**

It produces a sanitized failed trace. Failed dependencies are skipped downstream. A prior answer remains available if a later review or refinement fails. The benchmark can resume incomplete pipeline executions and retains the earlier attempts for accounting.

**What would you improve first?**

Add a larger curated workload and human review, then tune routing thresholds against latency and answer quality. Add semantic retrieval for recall and session quotas before sharing a live deployment widely.

## V2 interfaces

The [V2 architecture diagram](../README.md#architecture) shows how the React workspace shares the original engine with Streamlit. FastAPI serves the production bundle, workspace API, and NDJSON live events. The [original diagram](architecture.svg) documents the V1 path.

- `POST /api/preview` uses the actual analyser and planner without constructing a provider or running nodes. Alternative policies use their default confidence thresholds, while the selected policy can take the submitted override.
- `GET /api/replay` selects four completed published adaptive attempts. The frontend steps through recorded node order and exposes the recorded answer and run totals after the final step. The published data has no timed node trace.
- `POST /api/arena/stream` runs the fixed side before the adaptive side. Differences require successful paired results. The recorded comparison is available independently.
- Read-only mode and quota fallback allow evaluators to use planning and published evidence without credentials. See the [deployment guide](DEPLOYMENT.md).
