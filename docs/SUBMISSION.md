# NeuroRoute submission

**Category** · Adaptive AI Inference Orchestration & Observability

**Author** · Lakshay Chakravarti

**Repository** · [LakshayChakravarti/NeuroRoute](https://github.com/LakshayChakravarti/NeuroRoute)

## Short description

NeuroRoute allocates inference compute according to prompt complexity, tool needs, confidence, and routing policy. Its React workspace shows live execution events, compares prospective routes without using Gemini quota, and replays published runs. A 12-pair benchmark documents the trade-offs of the original balanced orchestration configuration.

## Technical description

A local complexity analyser identifies signals such as arithmetic, reasoning, ambiguity, and evidence needs. The Pydantic planner chooses Gemini roles and deterministic tools within validated dependencies, confidence gates, and call budgets. The executor follows the plan and reports timing, provider-reported usage, and sanitized failures.

The custom neobrutalist React workspace presents plans and actual outcomes in an interactive graph. Speed First, Balanced, Quality First, and Budget First change backend execution. Preview Route compares those strategies without executing tools or consuming Gemini quota. Recorded Replay and the recorded Arena comparison let judges inspect measured runs in read-only mode.

The published experiment completed 12 pairs. Mean latency was 6.41 s fixed and 4.83 s adaptive, with retrieval driving the difference. Both complex adaptive runs took longer, and adaptive attempted 16 model calls versus 12 fixed. Provider-reported tokens were 22.1% lower across 11 pairs with complete usage. The original experiment did not establish monetary cost savings. The V2 policies have yet to be independently benchmarked, and Gemini quota prevented verification of a successful live Arena pair.

[Product showcase](../README.md#product-showcase) · [Architecture](../README.md#architecture) · [Evidence and methodology](../evidence/phase5/README.md)

## Submission fields to complete

- Record and upload the [read-only demo](DEMO.md). Verify the viewing permissions before entering its URL in the portal.
- Add a verified hosted V2 URL if the portal requires one. Local production is verified and public hosting is pending. See [Deployment](DEPLOYMENT.md).
- Enter the repository URL, description, and project evidence in the hackathon portal.
