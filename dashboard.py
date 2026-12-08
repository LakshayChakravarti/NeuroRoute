"""Dashboard data preparation and execution graph serialization."""

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from pydantic import TypeAdapter, ValidationError

from benchmarks.runner import BENCHMARK_PATH
from core.executor import ExecutionResult
from core.metrics import ExecutionMetrics, ModelPricing
from core.planner import BelowConfidenceCondition
from core.providers import TokenUsage


ROOT = Path(__file__).resolve().parent
METRICS_DIRECTORY = ROOT / ".local" / "metrics"
PRICING_PATH = ROOT / ".local" / "pricing.json"

NODE_LABELS = {
    "FAST_MODEL": "Fast model", "ADVANCED_MODEL": "Advanced model",
    "CALCULATOR": "Calculator", "RETRIEVAL": "Local retrieval", "VERIFIER": "Verifier",
}
METHOD_LABELS = {"heuristic": "Local heuristic", "verifier_model": "Verifier model"}
_PRICING = TypeAdapter(dict[str, ModelPricing])


def load_pricing(path: Path) -> tuple[dict[str, ModelPricing], bool]:
    try:
        return _PRICING.validate_json(path.read_bytes()), False
    except FileNotFoundError:
        return {}, False
    except (OSError, ValidationError):
        return {}, True


def load_history(
    directory: Path, session_results: Iterable[ExecutionResult],
) -> tuple[list[ExecutionMetrics], int]:
    records: dict = {}
    unreadable = 0
    for path in directory.glob("*.json"):
        try:
            item = ExecutionMetrics.model_validate_json(path.read_bytes())
            if item.recorded_at is None:
                item.recorded_at = datetime.fromtimestamp(path.stat().st_mtime, UTC)
            elif item.recorded_at.tzinfo is None:
                item.recorded_at = item.recorded_at.replace(tzinfo=UTC)
            records[item.run_id] = item
        except (OSError, ValidationError, UnicodeError):
            unreadable += 1
    records.update((result.metrics.run_id, result.metrics) for result in session_results)
    return sorted(
        records.values(), key=lambda item: item.recorded_at or datetime.min.replace(tzinfo=UTC),
    ), unreadable


def token_fields(usage: TokenUsage | None) -> dict[str, int | None]:
    return {
        "Input": usage.prompt_tokens if usage else None,
        "Output": usage.output_tokens if usage else None,
        "Cached": usage.cached_tokens if usage else None,
        "Thought": usage.thought_tokens if usage else None,
        "Total": usage.total_tokens if usage else None,
    }


def optional_sum(values: Iterable[int | float | None]) -> int | float | None:
    available = [value for value in values if value is not None]
    return sum(available) if available else None


def history_frame(records: Iterable[ExecutionMetrics]) -> pd.DataFrame:
    rows = []
    for index, item in enumerate(records, start=1):
        tokens = token_fields(item.reported_usage)
        rows.append({
            "Execution": index, "Run ID": str(item.run_id), "Recorded at": item.recorded_at,
            "Status": ("Partial" if "failed" in item.node_statuses.values() else "Succeeded")
            if item.success else "Failed",
            "Complexity": item.complexity_category.value if item.complexity_category else None,
            "Latency (ms)": round(item.total_latency_ms, 2),
            "Model calls": item.attempted_model_calls,
            "Successful calls": item.successful_model_calls,
            "Models": ", ".join(item.model_ids),
            "Tool calls": len(item.tool_invocations),
            "Escalations": item.escalation_count,
            "Confidence": item.confidence_score,
            "Confidence method": METHOD_LABELS.get(item.confidence_method),
            "Input tokens": tokens["Input"], "Output tokens": tokens["Output"],
            "Cached tokens": tokens["Cached"], "Thought tokens": tokens["Thought"],
            "Reported tokens": tokens["Total"], "Calls with usage": item.calls_with_usage,
            "Estimated USD": item.estimated_cost_usd,
            "Path": " → ".join(NODE_LABELS[kind] for kind in item.selected_path),
        })
    return pd.DataFrame(rows).convert_dtypes()


def load_benchmark(path: Path) -> tuple[pd.DataFrame | None, bool]:
    try:
        frame = pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return None, False
    except (OSError, UnicodeError, pd.errors.ParserError):
        return None, True
    if frame.empty:
        return None, False
    if not {"prompt_id", "mode", "latency_ms", "model_calls"}.issubset(frame.columns):
        return None, True
    return frame, False


def execution_dot(result: ExecutionResult) -> str:
    colors = {
        "executed": ("#20392e", "#69d6a5"), "skipped": ("#222733", "#9aa5bb"),
        "failed": ("#3c2532", "#fa8296"),
    }
    traces = {trace.node_id: trace for trace in result.traces}
    graph_ids = {node.id: f"node_{node.order}" for node in result.plan.nodes}
    lines = [
        'digraph { graph [rankdir=TB, bgcolor="transparent", nodesep=0.35, ranksep=0.45]',
        'node [shape=box, style="rounded,filled", fontname="Arial", fontsize=13, '
        'fillcolor="#1a2240", color="#82a8ff", fontcolor="#edf0fa", margin="0.22,0.13"]',
        'edge [color="#6a7794", arrowsize=0.7, fontcolor="#efbe76", fontname="Arial", fontsize=10]',
        'input [label="User input"]; planning [label="Dynamic plan"];',
        f'analysis [label="Complexity: {result.assessment.score}/100 · {result.assessment.category.value}"];',
        "input -> analysis -> planning;",
    ]
    for node in result.plan.nodes:
        trace = traces.get(node.id)
        status = trace.status if trace else "skipped"
        fill, border = colors[status]
        heading = NODE_LABELS[node.type]
        if node.is_escalation:
            heading = f"Escalation · {heading}"
            if status == "executed":
                border = "#efbe76"
        label = [heading, status.title()]
        if trace is not None and trace.model_id:
            label.append(trace.model_id)
        if trace is not None and status != "skipped":
            precision = 2 if trace.latency_ms < 1 else 0
            label.append(f"{trace.latency_ms:,.{precision}f} ms")
        quoted = json.dumps("\n".join(label), ensure_ascii=False)
        graph_id = graph_ids[node.id]
        lines.append(f'{graph_id} [label={quoted}, fillcolor="{fill}", color="{border}"];')
        parents = [graph_ids[key] for key in node.dependencies] or ["planning"]
        for parent in parents:
            edge = ""
            if isinstance(node.condition, BelowConfidenceCondition):
                label = (
                    f', label="confidence < {result.plan.limits.confidence_threshold:.2f}"'
                    if parent == graph_ids[node.condition.source_node_id] else ""
                )
                edge = f' [color="#efbe76", style=dashed{label}]'
            lines.append(f"{parent} -> {graph_id}{edge};")
    final_color = "#69d6a5" if result.final_node_id else "#fa8296"
    final_label = "Final response" if result.final_node_id else "No final response"
    lines.append(f'final [label="{final_label}", color="{final_color}"];')
    if result.final_node_id in graph_ids:
        lines.append(f"{graph_ids[result.final_node_id]} -> final;")
        for node in result.plan.nodes:
            if node.type == "VERIFIER" and result.final_node_id in node.dependencies:
                lines.append(f"{graph_ids[node.id]} -> final [style=dotted];")
    else:
        used = {key for node in result.plan.nodes for key in node.dependencies}
        lines.extend(f"{graph_ids[node.id]} -> final [style=dotted];" for node in result.plan.nodes
                     if node.id not in used)
    return "\n".join([*lines, "}"])
