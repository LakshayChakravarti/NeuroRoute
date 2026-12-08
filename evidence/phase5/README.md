# NeuroRoute benchmark evidence

Run `80981cc6-8b28-4fc0-bb1f-f297d92e4dfd` completed all 12 prompt pairs using the verified Gemini configuration. The full run reused the five quick-mode pairs, including the adaptive migration pair recovered on resume. The CSV contains all 25 recorded pipeline attempts, including the partial attempt. It contains only responses to predefined public demo prompts.

| Role | Model ID |
|---|---|
| Fast | `gemini-3.5-flash-lite` |
| Advanced | `gemini-3-flash-preview` |
| Verifier | `gemini-3.1-flash-lite` |

| Measurement | Fixed | Adaptive |
|---|---:|---:|
| Completed executions | 12/12 | 12/12 |
| Mean latency | 6.41 s | 4.83 s |
| Median latency | 6.63 s | 1.66 s |
| Provider-reported tokens across all attempts | 12,679 | 11,808 |
| Model calls, attempted / successful | 12 / 12 | 16 / 15 |
| Tool invocations | 0 | 4 |
| Escalations | 0 | 0 |
| Objective checks passed | 5/6 | 6/6 |
| Estimated cost | N/A | N/A |

- Across all 12 completed pairs, adaptive latency was **24.7% lower**. The two retrieval cases drove the mean difference. Across the ten non-retrieval prompts, means were 5.58 s fixed and 5.61 s adaptive.
- Across the **11 pairs with complete reported token totals**, adaptive used **22.1% fewer tokens** (8,991 vs 11,546). The initial adaptive migration verifier request returned a Gemini API error and supplied no token usage. Its latency and attempted call are included, and its prompt pair is excluded from the token percentage.
- The two complex prompts were slower on the adaptive route. Migration took 19.39 s adaptive including the partial attempt and resume, versus 6.33 s fixed. Resilience took 17.16 s adaptive versus 13.08 s fixed.
- Both pipelines passed all four objective non-retrieval checks. Adaptive passed both fictional document checks and cited the expected evidence. Fixed passed one of two and had no local document access. This measures the retrieval-enabled pipeline's ability to use supplied evidence.
- No model pricing was configured. Open-ended responses remain available for human review. The sample and one live run are insufficient for claims of statistical significance or general model capability.

Generation used the configured provider defaults for answer calls. Adaptive used the same original prompts with plan-selected tool context and verification. Session latency excludes discovery and pacing between pipeline attempts.

- [Actual attempts and responses](results.csv)
- [Machine-readable summary](summary.json)
- [Run manifest](runs/80981cc6-8b28-4fc0-bb1f-f297d92e4dfd.json)
