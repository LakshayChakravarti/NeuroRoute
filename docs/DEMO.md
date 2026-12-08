# NeuroRoute demo

## Live walkthrough (2–3 minutes)

| Time | Action and narration |
|---|---|
| 0:00–0:20 | Open **Overview**. Explain that one fixed model path treats factual, arithmetic, and evidence-based work alike. Point to the configured model roles and the local analysis → validated plan → execution flow. |
| 0:20–0:40 | In **AI Playground**, select **Factual** and run `What is the capital of Japan?` at the default threshold of **0.70**. In prior live checks, the Fast role returned Tokyo. |
| 0:40–1:10 | Select **Arithmetic**, run `Calculate (18 + 6) * 3.`, and open **Tool evidence**. The deterministic result is **72**. Alternatively select **Handbook** and ask `How many annual leave days do full-time employees receive according to the employee handbook?` The fictional source states **18 days per calendar year**. |
| 1:10–1:35 | Open **Execution Graph**. Show the Calculator → Fast route or Local retrieval → Fast route. Expand a node to show actual model ID, latency, status, and token counts. |
| 1:35–2:00 | If time and quota allow, select **Escalation** and run `Compare rail and road freight for a small warehouse.` at **0.90**. Phase 3 observed 0.86 heuristic confidence, one Advanced call, and a remaining uncertainty warning. A live answer or confidence score may differ. |
| 2:00–2:40 | Open **Benchmark**. Show the 12 paired executions and side-by-side document responses. Note the 24.7% lower overall mean latency, nearly equal non-retrieval means, and slower complex prompts in adaptive mode. State that cost was unavailable and tokens were compared only across 11 pairs with complete usage. |
| 2:40–3:00 | Close with the engineering contributions. The validated plan controls execution, tool evidence is inspectable, and benchmarks can resume without repeating completed executions. |

## Backup demo without Gemini

1. Start the app or open the deployed read-only demo. Open **Benchmark** and select the published 12-pair run.
2. Open **Response review** and select `leave`. Compare the responses against the [fictional handbook](../knowledge_base/employee-handbook.md). Follow with `arithmetic` to show the calculator path.
3. Open **Recorded attempts** to show the verifier error and the resumed attempt. Download the CSV or open the [published benchmark evidence](../evidence/phase5/README.md).
4. Use the [architecture diagram](architecture.svg) to explain the plan gates. The default benchmark recorded no escalations. Discuss the prior 0.90 escalation check separately.

## Screenshot walkthrough

Use a clean browser window at 100% zoom. Keep configuration editors and unrelated tabs outside the capture. Save viewport PNGs under `docs/screenshots/`.

| Filename | What to capture |
|---|---|
| `overview.png` | Overview after one successful run so the measured summary is visible |
| `playground.png` | The real arithmetic response and run metrics |
| `execution-graph.png` | Calculator → Fast model → Final response |
| `analytics.png` | Aggregate metrics and the first charts |
| `benchmark.png` | Published run, paired metrics, and completeness indicator |
| `escalation.png` | The executed conditional path or the confidence tab with escalation details, if available |

## V2 read-only walkthrough

1. Open the production workspace and choose Playground.
2. Select the calculator example, then choose **Preview Route**. Compare the four actual plans generated from the same prompt.
3. Choose **Inspect planned graph**. Inspect the calculator and its dependencies. Planned nodes show no runtime metrics.
4. Open **Recorded Replay** in Execution Graph. Step through the arithmetic or handbook route, then inspect the recorded answer and run totals. The evidence supports manual inspection of node order.
5. Open `#recorded-arena` to compare the published arithmetic pair, then open Benchmark to explain the original experiment and its limitations.

Use the read-only walkthrough when Gemini returns HTTP 429. Live NDJSON worked for the V2 Playground. Successful live Arena comparison remains unverified. The published benchmark covers the original balanced configuration, and monetary cost reduction remains unestablished.
