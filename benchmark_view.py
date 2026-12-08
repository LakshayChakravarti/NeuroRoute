"""Streamlit controls and evidence views for fixed and adaptive benchmarks."""

from collections import Counter
from pathlib import Path
from uuid import UUID

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from benchmarks.analysis import BenchmarkSummary, outcomes_for, summarize
from benchmarks.dataset import CASES, QUICK_IDS, RUBRIC
from benchmarks.runner import (
    BENCHMARK_PATH, BenchmarkAttempt, BenchmarkError, BenchmarkRun, BenchmarkStore, configured_benchmark, csv_record,
    export_csv, run_benchmark,
)
from core.providers import GeminiProvider, GeminiSettings, ProviderError
from dashboard import NODE_LABELS, PRICING_PATH, ROOT, load_benchmark, load_pricing


def _launch(
    settings: GeminiSettings, store: BenchmarkStore, ids: tuple[str, ...], *,
    resume: UUID | None = None,
) -> BenchmarkRun | None:
    pricing, invalid = load_pricing(PRICING_PATH)
    if invalid:
        st.error("The local pricing file is invalid.")
        return None
    provider = None
    bar = st.progress(0, text="Checking configured Gemini models…")
    current = st.empty()
    try:
        provider = GeminiProvider(settings)
        config = configured_benchmark(provider, settings, pricing)

        def progress(row: BenchmarkAttempt, done: int, total: int) -> None:
            outcome = "Complete" if row.completed else "Partial" if row.success else "Failed"
            bar.progress(done / total, text=f"{row.prompt_id} · {row.mode} · {outcome} · {done}/{total} complete")
            current.empty()

        return run_benchmark(
            provider, config, ids, store=store, resume=resume, progress=progress,
            on_start=lambda key, mode, attempt: current.caption(f"Running {key} · {mode} · attempt {attempt}"),
        )
    except BenchmarkError as exc:
        st.error(str(exc))
    except (ProviderError, OSError, ValidationError):
        st.error("Benchmark could not start. Check Gemini configuration and the local results directory.")
    finally:
        if provider is not None:
            provider.close()
    return None


def _decimal(value: float | None, places: int = 2) -> str:
    return f"{value:,.{places}f}" if value is not None else "N/A"


def _overview(summary: BenchmarkSummary) -> None:
    table = []
    for mode, stats in summary.pipeline.items():
        table.append({
            "Pipeline": mode.title(), "Executed": stats.recorded, "Complete": stats.completed,
            "Success rate": f"{stats.successful}/{stats.recorded}" if stats.recorded else "N/A",
            "Failed": stats.failed, "Partial": stats.partial, "Failed or partial attempts": stats.failed_attempts,
            "Avg latency (ms)": _decimal(stats.average_latency_ms), "Median (ms)": _decimal(stats.median_latency_ms),
            "Reported tokens": stats.reported_tokens, "Calls with total tokens": stats.calls_with_total_tokens,
            "Avg reported tokens": _decimal(stats.average_reported_tokens),
            "Model calls": stats.model_calls, "Avg calls": _decimal(stats.average_model_calls),
            "Tools": stats.tools, "Escalations": stats.escalations,
            "Estimated USD": _decimal(stats.estimated_cost_usd, 6),
            "Objective passed": f"{stats.objective_passed}/{stats.objective_evaluated}" if stats.objective_evaluated else "N/A",
        })
    st.dataframe(pd.DataFrame(table).convert_dtypes(), hide_index=True, width="stretch")
    columns = st.columns(3)
    for column, label, comparison in zip(
        columns, ("Latency", "Reported tokens", "Estimated cost"), (summary.latency, summary.tokens, summary.cost),
        strict=True,
    ):
        ratio = comparison.reduction_percent
        text = "N/A" if ratio is None else f"{abs(ratio):.1f}% {'lower' if ratio >= 0 else 'higher'}"
        column.metric(label, text, border=True, help=f"Adaptive relative to fixed, {comparison.pairs} comparable prompt pairs")
    st.caption("Relative changes use completed pairs with the required measurements. Recorded attempts include failures "
               "and retries. Latency excludes pauses between attempts. Small-sample results are preliminary.")
    groups = []
    for label, group in (("Retrieval", summary.retrieval), ("Non-retrieval", summary.non_retrieval)):
        for mode, stats in group.items():
            if stats.recorded:
                groups.append({"Task subset": label, "Pipeline": mode.title(), "Recorded executions": stats.recorded,
                               "Objective passes": stats.objective_passed, "Objectively graded": stats.objective_evaluated})
    if groups:
        st.dataframe(pd.DataFrame(groups), hide_index=True, width="stretch")


def _charts(run: BenchmarkRun, attempts: list[BenchmarkAttempt]) -> None:
    outcomes = outcomes_for(run, attempts)
    if not outcomes:
        return
    frame = pd.DataFrame([{
        "Prompt": item.latest.prompt_id, "Category": item.latest.category.title(),
        "Pipeline": item.latest.mode.title(), "Latency (ms)": item.latency_ms,
        "Reported tokens": item.reported_tokens, "Model calls": item.model_calls,
    } for item in outcomes])
    st.caption("Charts show recorded executions, including failed attempts. Each metric uses available measurements.")
    left, right = st.columns(2)
    with left:
        st.subheader("Latency by prompt")
        st.bar_chart(frame, x="Prompt", y="Latency (ms)", color="Pipeline", stack=False)
        st.subheader("Model calls by prompt")
        st.bar_chart(frame, x="Prompt", y="Model calls", color="Pipeline", stack=False)
    with right:
        st.subheader("Reported tokens by prompt")
        tokens = frame.dropna(subset=["Reported tokens"])
        if not tokens.empty:
            st.bar_chart(tokens, x="Prompt", y="Reported tokens", color="Pipeline", stack=False)
        else:
            st.caption("Gemini has not reported token totals for this run.")
        st.subheader("Average latency by category")
        categories = frame.groupby(["Category", "Pipeline"], as_index=False)["Latency (ms)"].mean()
        st.bar_chart(categories, x="Category", y="Latency (ms)", color="Pipeline", stack=False)
    paths = Counter(" → ".join(NODE_LABELS[kind] for kind in row.latest.path) for row in outcomes
                    if row.latest.mode == "adaptive" and row.latest.path)
    if paths:
        st.subheader("Adaptive execution paths")
        st.bar_chart(pd.DataFrame(paths.items(), columns=["Path", "Executions"]),
                     x="Path", y="Executions", horizontal=True)


def _review(run: BenchmarkRun, attempts: list[BenchmarkAttempt]) -> None:
    prompt_id = st.selectbox("Inspect a prompt", run.prompt_ids)
    case = CASES.get(prompt_id)
    if case:
        st.text(case.prompt)
        if case.expected_answer:
            st.text(f"Expected answer: {case.expected_answer}")
        if case.evidence:
            st.text(f"Reference evidence: {case.evidence}")
        with st.expander("Quality evaluation criteria", expanded=True):
            for criterion in case.criteria:
                st.text(criterion)
            for label, definition in RUBRIC.items():
                st.text(f"{label} — {definition}")
    for column, mode in zip(st.columns(2), ("fixed", "adaptive"), strict=True):
        with column:
            st.subheader(mode.title())
            rows = [row for row in attempts if row.prompt_id == prompt_id and row.mode == mode]
            if not rows:
                st.info("This execution has no saved result.")
                continue
            row = max(rows, key=lambda item: item.attempt)
            st.caption(f"Objective check: {row.correctness} · "
                       f"{'Complete' if row.completed else 'Partial' if row.success else 'Failed'}")
            if row.evidence_cited is not None:
                st.caption(f"Expected chunk cited: {'Yes' if row.evidence_cited else 'No'}")
            if row.answer:
                st.markdown(row.answer, unsafe_allow_html=False)
            for error in row.errors:
                st.error(error)
            st.text("Model IDs: " + (", ".join(row.model_ids) or "Unavailable"))
            st.text("Path: " + (" → ".join(NODE_LABELS[kind] for kind in row.path) or "Unavailable"))


def render_benchmark(settings: GeminiSettings | None, path: Path) -> None:
    st.title("Benchmark")
    fixed, adaptive = st.columns(2)
    with fixed.container(border=True):
        st.subheader("Fixed inference")
        st.write("Each prompt goes directly to the configured advanced model.")
    with adaptive.container(border=True):
        st.subheader("Adaptive inference")
        st.write("The same prompts use NeuroRoute’s dynamic execution plans.")
    st.caption("This compares complete inference pipelines. Fixed inference has no access to the local documents.")
    store = BenchmarkStore(path)
    try:
        runs = store.runs()
    except (BenchmarkError, ValueError):
        st.error("Saved benchmark run metadata could not be read.")
        return

    left, right = st.columns(2)
    quick = left.button("Quick Benchmark", type="primary", disabled=settings is None)
    full = right.button("Full Benchmark", disabled=settings is None)
    with st.expander("Resume or extend a run"):
        resume_id = st.selectbox("Saved run to resume", [run.run_id for run in runs], format_func=str, index=None)
        expand = st.checkbox("Include the full dataset", value=False)
        resume = st.button("Resume Benchmark", disabled=settings is None or resume_id is None)
    if settings and (quick or full or resume):
        target = tuple(CASES) if full or (resume and expand) else (
            QUICK_IDS if quick else next(run.prompt_ids for run in runs if run.run_id == resume_id)
        )
        finished = _launch(settings, store, target, resume=resume_id if resume else None)
        if finished:
            st.session_state["benchmark_selected_run"] = finished.run_id
            runs = store.runs()

    if not runs and path == BENCHMARK_PATH and not path.exists():
        published = BenchmarkStore(ROOT / "evidence" / "phase5" / "results.csv")
        try:
            published_runs = published.runs()
        except (BenchmarkError, ValueError):
            st.warning("Published benchmark metadata could not be read.")
        else:
            if published_runs:
                runs, store = published_runs, published
                st.caption("Showing published benchmark evidence. New executions are saved locally.")

    if not runs:
        frame, invalid = load_benchmark(path)
        if invalid:
            st.warning("Benchmark results could not be loaded.")
        elif frame is None:
            st.info("No benchmark results are available yet. Run the quick or full benchmark to collect evidence.")
        else:
            st.caption("Imported results without a run manifest.")
            st.dataframe(frame, hide_index=True, width="stretch")
        return

    by_id = {run.run_id: run for run in runs}
    chosen = st.selectbox("Benchmark run", list(by_id), key="benchmark_selected_run",
                          format_func=lambda value: f"{str(value)[:8]} · {by_id[value].started_at:%Y-%m-%d %H:%M UTC}")
    run = by_id[chosen]
    try:
        attempts = [row for row in store.read_attempts() if row.run_id == chosen]
    except BenchmarkError as exc:
        st.error(str(exc))
        return
    summary = summarize(run, attempts)
    message = f"{summary.completed_prompt_pairs}/{summary.planned_prompt_pairs} completed prompt pairs"
    if summary.complete:
        st.success(message)
    else:
        st.warning(f"Incomplete run · {message}. {run.stopped_reason or 'Resume to finish pending executions.'}")
    st.caption(" · ".join(f"{role.title()}: {model}" for role, model in run.config.model_ids.items()))
    compare, review, export = st.tabs(["Comparison", "Response review", "Recorded attempts"])
    with compare:
        _overview(summary)
        _charts(run, attempts)
    with review:
        _review(run, attempts)
    with export:
        if attempts:
            frame = pd.DataFrame(csv_record(row) for row in attempts).drop(columns=["answer"])
            st.dataframe(frame, hide_index=True, width="stretch")
            st.download_button("Download benchmark CSV", export_csv(attempts), file_name=f"benchmark-{chosen}.csv",
                               mime="text/csv")
        else:
            st.info("No attempts have been saved for this run.")
