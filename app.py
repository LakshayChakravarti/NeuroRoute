"""NeuroRoute Streamlit dashboard."""

from collections import Counter
from collections.abc import Mapping
import os

import pandas as pd
import streamlit as st

from benchmark_view import render_benchmark
from core.executor import ExecutionEngine, ExecutionResult
from core.metrics import ExecutionMetrics
from core.planner import BelowConfidenceCondition, ExecutionLimits
from core.providers import GeminiProvider, GeminiSettings, ProviderError
from dashboard import (
    BENCHMARK_PATH, METHOD_LABELS, METRICS_DIRECTORY, NODE_LABELS, PRICING_PATH,
    execution_dot, history_frame, load_history, load_pricing, optional_sum, token_fields,
)


PAGES = ("Overview", "AI Playground", "Execution Graph", "Analytics", "Benchmark")
EXAMPLES = (
    ("Factual", "What is the capital of Japan?"),
    ("Arithmetic", "Calculate (18 + 6) * 3."),
    ("Handbook", "How many annual leave days do full-time employees receive according to the employee handbook?"),
    ("Reasoning", "Compare three database migration strategies under constraints of downtime, cost and rollback risk. "
                  "Rank them and justify your recommendation. First outline assumptions for each strategy, "
                  "then show the ranking in a table and identify edge cases."),
    ("Escalation", "Compare rail and road freight for a small warehouse."),
)
STATUS = {"executed": ("Executed", "green"), "skipped": ("Skipped", "gray"), "failed": ("Failed", "red")}

STYLE = """
<style>
.block-container { max-width: 1320px; padding-top: 3.6rem; }
[data-testid="stSidebar"] { border-right: 1px solid #303748; }
.nr-brand { display:flex; gap:.75rem; align-items:center; margin: .3rem 0 .5rem; }
.nr-mark { background:#233251; color:#a8c1ff; border:1px solid #394e78; border-radius:9px;
           width:32px; height:32px; display:grid; place-items:center; font:700 .85rem monospace; }
.nr-wordmark { font-size:1.2rem; font-weight:750; letter-spacing:-.02em; }
[data-testid="stMetric"] { background:#191d28; border-color:#303748; }
[data-testid="stMetricValue"] { font-variant-numeric:tabular-nums; font-size:1.6rem; }
[data-testid="stGraphVizChart"] { overflow-x:auto; margin-inline:auto; }
h1, h2, h3 { letter-spacing:-.025em; }
@media (max-width:760px) { .block-container { padding-top: 3.25rem; } }
</style>
"""


def _number(value: int | float | None) -> str:
    return f"{value:,}" if value is not None else "Unavailable"


def _cost(value: float | None) -> str:
    return f"${value:.6f}" if value is not None else "Unavailable"


def _aggregate(records: list[ExecutionMetrics], *, analytics: bool = False) -> None:
    count = len(records)
    if not count:
        st.info("No executions recorded yet. Run a prompt in AI Playground to populate metrics.")
        return
    successful = sum(record.success for record in records)
    escalated = sum(record.escalation_count > 0 for record in records)
    attempts = sum(record.attempted_model_calls for record in records)
    latency = sum(record.total_latency_ms for record in records) / count
    usage = optional_sum(token_fields(record.reported_usage)["Total"] for record in records)
    costs = [record.estimated_cost_usd for record in records if record.estimated_cost_usd is not None]
    cost = sum(costs) if costs else None
    covered = sum(record.calls_with_usage for record in records)
    top = st.columns(4)
    top[0].metric("Executions", f"{count:,}", border=True)
    top[1].metric("Successful runs", f"{successful:,} / {count:,}",
                  help="An execution is successful when an answer is available. Node failures may still occur.",
                  border=True)
    top[2].metric("Average latency", f"{latency / 1_000:.2f} s", border=True)
    top[3].metric("Model calls", f"{attempts:,}", help="Includes failed attempts and verifier calls.", border=True)
    bottom = st.columns(4)
    bottom[0].metric("Escalation rate", f"{escalated / count:.0%}", border=True)
    bottom[1].metric("Reported tokens", _number(usage), border=True)
    bottom[2].metric("Estimated cost", _cost(cost), border=True)
    if analytics:
        bottom[3].metric("Escalations", f"{sum(record.escalation_count for record in records):,}", border=True)
        st.caption(f"Success rate {successful / count:.0%} · Successful executions include partial runs with an answer.")
    st.caption(f"Usage metadata on {covered:,} of {attempts:,} model calls · Cost estimates available for "
               f"{len(costs):,} of {count:,} executions.")


def _overview(records: list[ExecutionMetrics], settings: GeminiSettings | None) -> None:
    st.title("Overview")
    st.write("NeuroRoute selects computational paths based on task complexity, tool requirements, and confidence.")
    st.button("Open AI Playground", type="primary", on_click=_navigate, args=("AI Playground",))
    st.subheader("Execution summary")
    _aggregate(records)
    config, flow = st.columns([1, 1])
    with config:
        with st.container(border=True):
            st.subheader("Configured model roles")
            for name in ("Fast", "Advanced", "Verifier"):
                value = getattr(settings, f"{name.lower()}_model") if settings else ""
                st.text(f"{name}: {value or ('Auto-discovery on run' if settings else 'Unavailable')}")
            st.caption("Roles describe how the planner uses models. Relative model capability has not been measured here.")
    with flow:
        with st.container(border=True):
            st.subheader("Orchestration flow")
            st.markdown("**Input → Analysis → Planning → Execution**")
            st.markdown("**Evaluation → Conditional escalation → Response**")
            st.caption("The validated plan controls which tools and models actually run.")


def _navigate(page: str) -> None:
    st.session_state["navigation"] = page


def _select_example(label: str, prompt: str) -> None:
    st.session_state["prompt"] = prompt
    if label == "Escalation":
        st.session_state["threshold"] = 0.90


def _latest() -> ExecutionResult | None:
    return next(reversed(st.session_state["runs"].values()), None)


def _run_prompt(settings: GeminiSettings, prompt: str, limits: ExecutionLimits) -> None:
    pricing, invalid = load_pricing(PRICING_PATH)
    if invalid:
        st.warning("The local pricing file could not be read. Cost estimates are unavailable for this run.")
    provider = None
    try:
        provider = GeminiProvider(settings)
        result = ExecutionEngine(provider, pricing=pricing, metrics_directory=METRICS_DIRECTORY).run(prompt, limits)
    except (ProviderError, ValueError, OSError):
        st.session_state["last_request_status"] = "Last request failed"
        st.error("The request could not start. Check Gemini configuration and try again.")
        return
    finally:
        if provider is not None:
            provider.close()
    st.session_state["last_request_status"] = (
        "Last run had node errors" if result.errors else "Inference verified"
    ) if result.metrics.success else "Last request failed"
    runs = st.session_state["runs"]
    runs[str(result.metrics.run_id)] = result
    if len(runs) > 30:
        del runs[next(iter(runs))]


def _playground(settings: GeminiSettings | None, *, live_enabled: bool = True) -> None:
    st.title("AI Playground")
    st.caption("Run a prompt and inspect the route, evidence, and confidence assessment.")
    with st.container(border=True):
        examples = st.columns(len(EXAMPLES))
        for column, (label, prompt) in zip(examples, EXAMPLES, strict=True):
            column.button(label, on_click=_select_example, args=(label, prompt), width="stretch")
        prompt = st.text_area("Prompt", key="prompt", height=150, placeholder="Enter a task for NeuroRoute…")
        threshold = st.slider("Confidence threshold", 0.0, 1.0, 0.70, step=0.01, key="threshold",
                              help="A planned escalation can run when confidence falls below this value.")
        with st.expander("Execution limits"):
            left, right = st.columns(2)
            calls = left.number_input("Maximum model calls", min_value=1, value=3, step=1)
            escalations = right.number_input("Maximum escalations", min_value=0, value=1, step=1)
        if st.button("Run Inference", type="primary", disabled=settings is None):
            if not prompt.strip():
                st.warning("Enter a prompt to start an execution.")
            else:
                with st.spinner("Executing the selected plan…", show_time=True):
                    _run_prompt(settings, prompt.strip(), ExecutionLimits(
                        confidence_threshold=threshold, max_model_calls=calls, max_escalations=escalations,
                    ))
    if not live_enabled:
        st.info("Live inference is disabled in this deployment. Explore published results in Benchmark.")
    elif settings is None:
        st.warning("Set GEMINI_API_KEY in the local .env file and check the provider settings.")
    result = _latest()
    if result is None:
        st.info("Results and execution details appear here after your first run.")
        return
    _show_result(result)


def _show_result(result: ExecutionResult) -> None:
    metrics = result.metrics
    with st.container(border=True):
        st.subheader("Final response")
        st.caption("Most recent run")
        with st.expander("Submitted prompt"):
            st.text(result.prompt)
        if result.final_response is not None:
            st.markdown(result.final_response, unsafe_allow_html=False)
        else:
            st.error("This execution did not produce an answer.")
        for warning in result.warnings:
            st.warning(warning)
        for error in result.errors:
            st.error(error)
    columns = st.columns(5)
    columns[0].metric("Latency", f"{metrics.total_latency_ms / 1_000:.2f} s", border=True)
    columns[1].metric("Model calls", f"{metrics.successful_model_calls}/{metrics.attempted_model_calls}", border=True,
                      help="Model responses received / calls attempted")
    columns[2].metric("Tokens", _number(token_fields(metrics.reported_usage)["Total"]), border=True,
                      help="Provider-reported total tokens")
    columns[3].metric("Tool calls", len(metrics.tool_invocations), border=True)
    columns[4].metric("Escalations", metrics.escalation_count, border=True)
    st.caption(f"Estimated cost {_cost(metrics.estimated_cost_usd)} · "
               f"Usage metadata on {metrics.calls_with_usage} of {metrics.attempted_model_calls} calls.")
    assessment_tab, plan_tab, confidence_tab, evidence_tab = st.tabs(
        ["Complexity", "Execution plan", "Confidence", "Tool evidence"],
    )
    with assessment_tab:
        assessment = result.assessment
        st.markdown(f"**{assessment.score}/100 · {assessment.category.value}**")
        st.text(f"Task type: {assessment.task_type.value.replace('_', ' ')}")
        st.text("Requirements: " + (", ".join(assessment.requirements) or "None identified"))
        for reason in assessment.reasons:
            st.text(reason)
        with st.expander("Scoring signals"):
            st.table({"Signal": list(assessment.signals.model_dump()), "Points": list(assessment.signals.model_dump().values())})
    with plan_tab:
        for node in result.plan.nodes:
            label = NODE_LABELS[node.type] + (" · conditional" if node.is_escalation else "")
            st.text(f"{node.order}. {label} — {node.reason}")
        st.button("Open Execution Graph", on_click=_navigate, args=("Execution Graph",))
    with confidence_tab:
        confidence = result.confidence
        if confidence is None:
            st.info("Confidence is unavailable for this run.")
        else:
            st.markdown(f"**{confidence.score:.2f} · {METHOD_LABELS[confidence.method]}**")
            st.caption("Approximate assessment. Scores are uncalibrated.")
            st.text(confidence.explanation)
            for issue in confidence.issues:
                st.text(issue)
            st.text(f"Escalation recommended: {'Yes' if confidence.recommend_escalation else 'No'}")
        for escalation in result.escalations:
            st.text(escalation.reason)
            after = f"{escalation.confidence_after.score:.2f}" if escalation.confidence_after else "unavailable"
            st.text(f"{escalation.original_model_id or 'Unknown'} → {escalation.escalation_model_id or 'Unknown'} "
                    f"· {escalation.confidence_before.score:.2f} → {after}")
    with evidence_tab:
        if not (result.calculations or result.retrieved_chunks):
            st.info("No calculator or retrieval output was recorded.")
        if result.calculations:
            st.markdown("**Calculator output**")
            for expression, answer in result.calculations.items():
                st.code(f"{expression} = {answer}", language=None)
        for chunk in result.retrieved_chunks:
            with st.expander(f"{chunk.chunk_id} · relevance {chunk.relevance:.2f}"):
                st.text(f"Source: {chunk.source}")
                st.text(chunk.text)


def _graph() -> None:
    st.title("Execution Graph")
    runs = st.session_state["runs"]
    if not runs:
        st.info("Run a prompt in AI Playground to inspect its execution graph.")
        return
    options = list(reversed(runs))
    selection = st.selectbox("Execution", options, format_func=lambda run_id: f"{run_id[:8]} · "
                            f"{runs[run_id].assessment.category.value}")
    result = runs[selection]
    st.caption("Green executed · Gray skipped · Red failed · Dashed amber conditional escalation")
    with st.container(border=True):
        try:
            st.graphviz_chart(execution_dot(result), width="content", alt="Execution plan and node outcomes")
        except (ImportError, RuntimeError, ValueError, st.errors.StreamlitAPIException):
            st.info("Graph rendering is unavailable. Use the execution timeline below.")
    st.subheader("Execution timeline")
    traces = {trace.node_id: trace for trace in result.traces}
    for node in result.plan.nodes:
        trace = traces.get(node.id)
        status, color = STATUS[trace.status if trace else "skipped"]
        with st.expander(f"{node.order}. {NODE_LABELS[node.type]} · {status}", expanded=bool(trace and trace.error)):
            st.badge(status, color=color)
            if node.is_escalation:
                st.badge("Conditional escalation", color="orange")
            st.text(f"Node ID: {node.id}")
            st.text(f"Selection reason: {node.reason}")
            st.text(f"Dependencies: {', '.join(node.dependencies) or 'None'}")
            if isinstance(node.condition, BelowConfidenceCondition):
                st.text(f"Condition: {node.condition.source_node_id} confidence below "
                        f"{result.plan.limits.confidence_threshold:.2f}")
            else:
                st.text("Condition: run after successful dependencies")
            if trace:
                st.text(f"Execution reason: {trace.reason}")
                st.text(f"Actual model: {trace.model_id or 'Unavailable'}")
                st.text(f"Latency: {trace.latency_ms:,.2f} ms" if trace.status != "skipped" else "Latency: Not run")
                st.text("Reported tokens: " + " · ".join(f"{name} {_number(value)}"
                                                        for name, value in token_fields(trace.usage).items()))
                if trace.output is not None:
                    st.code(trace.output, language=None, height=180)
                if trace.error:
                    st.error(trace.error)


def _analytics(records: list[ExecutionMetrics]) -> None:
    st.title("Analytics")
    _aggregate(records, analytics=True)
    if not records:
        return
    frame = history_frame(records)
    charts = st.columns(2)
    with charts[0]:
        st.subheader("Latency by execution")
        if len(frame) == 1:
            st.scatter_chart(frame, x="Execution", y="Latency (ms)")
        else:
            st.line_chart(frame, x="Execution", y="Latency (ms)")
        st.subheader("Model usage")
        models = Counter(model for record in records for model in record.model_ids)
        if models:
            st.bar_chart(pd.DataFrame(models.items(), columns=["Model", "Calls"]), x="Model", y="Calls", horizontal=True)
            st.caption(f"Actual model IDs recorded for {sum(models.values())} calls.")
        else:
            st.caption("No actual model IDs were recorded.")
        st.subheader("Confidence distribution")
        confidence = frame.dropna(subset=["Confidence", "Confidence method"]).copy()
        if not confidence.empty:
            confidence["Score range"] = pd.cut(
                confidence["Confidence"], [0, 0.2, 0.4, 0.6, 0.8, 1], include_lowest=True,
                labels=["0–0.20", ">0.20–0.40", ">0.40–0.60", ">0.60–0.80", ">0.80–1"],
            )
            scores = confidence.groupby(["Score range", "Confidence method"], observed=True).size().reset_index(name="Runs")
            st.bar_chart(scores, x="Score range", y="Runs", color="Confidence method")
            st.caption("Scores are approximate and grouped by assessment method.")
        else:
            st.caption("No confidence assessments were recorded.")
    with charts[1]:
        st.subheader("Reported tokens by execution")
        tokens = frame.dropna(subset=["Reported tokens"])
        if not tokens.empty:
            st.bar_chart(tokens, x="Execution", y="Reported tokens")
        else:
            st.caption("No total token counts were reported.")
        st.subheader("Complexity distribution")
        categories = frame["Complexity"].value_counts().rename_axis("Category").reset_index(name="Executions")
        if not categories.empty:
            st.bar_chart(categories, x="Category", y="Executions")
        else:
            st.caption("No complexity categories were recorded.")
        st.subheader("Escalations by execution")
        st.bar_chart(frame, x="Execution", y="Escalations", color="#efbe76")
    st.subheader("Execution history")
    st.dataframe(frame.iloc[::-1], hide_index=True, width="stretch", column_order=[
        "Run ID", "Recorded at", "Status", "Complexity", "Latency (ms)", "Model calls", "Escalations",
        "Reported tokens", "Confidence", "Confidence method", "Estimated USD",
    ])
    st.download_button("Export execution metrics CSV", data=frame.to_csv(index=False), mime="text/csv",
                       file_name="neuroroute-executions.csv")
    by_id = {str(item.run_id): item for item in reversed(records)}
    picked = st.selectbox("Inspect a run", list(by_id))
    st.json(by_id[picked].model_dump(mode="json"), expanded=False)


def _dashboard_configuration() -> tuple[GeminiSettings | None, bool]:
    try:
        secrets = st.secrets.get("neuroroute", {})
    except st.errors.StreamlitSecretNotFoundError:
        secrets = {}
    except st.errors.StreamlitAPIException:
        return None, False
    if not isinstance(secrets, Mapping):
        return None, False
    fallback = {key: str(value) for key, value in secrets.items() if isinstance(value, (str, int, float))}
    try:
        settings = GeminiSettings.from_env(fallback) if fallback else GeminiSettings.from_env()
    except ProviderError:
        settings = None
    flag = os.getenv("NEUROROUTE_ENABLE_LIVE", fallback.get("NEUROROUTE_ENABLE_LIVE", "true"))
    return settings, flag.strip().casefold() in {"true", "1", "yes", "on"}


def main() -> None:
    st.set_page_config(page_title="NeuroRoute", layout="wide", initial_sidebar_state="auto")
    st.markdown(STYLE, unsafe_allow_html=True)
    st.session_state.setdefault("runs", {})
    settings, live_enabled = _dashboard_configuration()
    live_settings = settings if live_enabled else None
    with st.sidebar:
        st.markdown('<div class="nr-brand"><span class="nr-mark">NR</span>'
                    '<span class="nr-wordmark">NeuroRoute</span></div>', unsafe_allow_html=True)
        st.caption("Adaptive AI Inference Orchestrator")
        page = st.radio("Navigation", PAGES, key="navigation", label_visibility="collapsed")
        st.divider()
        st.caption("Gemini provider")
        if not live_enabled:
            st.badge("Read-only mode", color="blue")
        else:
            st.badge("Configured" if settings else "Configuration required", color="blue" if settings else "orange")
        status_hint = st.empty()

    if page in ("Overview", "Analytics"):
        records, unreadable = load_history(METRICS_DIRECTORY, st.session_state["runs"].values())
        if page == "Overview":
            _overview(records, settings)
        else:
            _analytics(records)
        if unreadable:
            st.warning(f"Skipped {unreadable} unreadable metrics records.")
    elif page == "AI Playground":
        _playground(live_settings, live_enabled=live_enabled)
    elif page == "Execution Graph":
        _graph()
    else:
        render_benchmark(live_settings, BENCHMARK_PATH)
    if live_settings:
        status_hint.caption(st.session_state.get("last_request_status", "Connection checked on inference."))


if __name__ == "__main__":
    main()
