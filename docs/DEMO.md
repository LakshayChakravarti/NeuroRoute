# NeuroRoute V2 demo

Start the [read-only production app](../README.md#getting-started). This walkthrough requires no Gemini key.

| Time | Action and narration |
|---|---|
| 0:00–0:20 | Open **Overview**. Explain that NeuroRoute builds a compute plan around the needs of each prompt. |
| 0:20–0:55 | In **Playground**, choose **Calculator** or enter `Calculate (18 + 6) * 3.` Select **Preview Route**. Compare the four generated plans and explain the call limits. |
| 0:55–1:20 | Open **Inspect planned graph**. Inspect the calculator and Fast model dependency. The graph is planned, so there are no measured outcomes. |
| 1:20–1:55 | Switch to **Recorded Replay**, choose calculator-assisted inference, and step through the published route. Show the recorded answer and run totals. |
| 1:55–2:20 | Open `/#recorded-arena` and show the published fixed and adaptive arithmetic executions side by side. |
| 2:20–3:00 | Open **Benchmark**. Explain the 12 pairs, the retrieval contribution, and the 11-pair token comparison. Both complex prompts took longer adaptively, and the run did not establish cost savings. |

Try the prompt `Compare rail and road freight for a small warehouse.` to inspect the effects of a higher confidence threshold and a policy that allows refinement. A conditional node represents a planned gate.

Earlier live Playground inference verified actual NDJSON streaming. Gemini quota prevented a successful live Arena comparison from being verified. The recorded arithmetic comparison comes from the original benchmark. See [published evidence](../evidence/phase5/README.md) and [approved captures](screenshots/README.md).
