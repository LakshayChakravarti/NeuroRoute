# Capture the dashboard screenshots

1. From the repository root, run `python -m streamlit run app.py` using the installed virtual environment. Open the printed local URL in a clean Chrome or Edge window. Maximize the window.
2. In **AI Playground**, select **Arithmetic** and run it once with Gemini configured. Use that same browser tab throughout. The result should show **72**, and **Tool evidence** shows the calculator output. Scroll so the result and metrics are visible.
3. Press **Windows+Shift+S**, choose the rectangular snip tool, and select only the dashboard viewport. Open the capture notification in Snipping Tool, select **Save as**, and save a PNG in this directory. Review the image before uploading it.

| Save as | View to show |
|---|---|
| `playground.png` | The real arithmetic answer and run metrics |
| `execution-graph.png` | **Execution Graph**, with the calculator and Fast model nodes visible |
| `overview.png` | **Overview**, with observed metrics and model roles after the arithmetic run |
| `analytics.png` | **Analytics**, with the run summary and charts |
| `benchmark.png` | **Benchmark**, with 12/12 completed pairs and the paired metrics |
| `escalation.png` | Optional. Open **Escalation** in AI Playground, confirm the **0.90** threshold, and run once. If the Advanced refinement executes, capture the dashed conditional path in **Execution Graph** or the confirmed escalation in **Confidence**. |

Keep browser chrome, unrelated tabs, credentials, and configuration panels outside the snip. Benchmark loads the published data without a key. The Playground and session graph require a successful live run. Once captured, embed the Playground and Benchmark PNGs in the root README with relative paths.
