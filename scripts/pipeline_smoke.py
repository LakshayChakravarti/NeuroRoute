"""Run a prompt or a small set of live NeuroRoute pipeline checks."""

import argparse
import json
from pathlib import Path

from core.executor import ExecutionEngine, ExecutionResult
from core.planner import ExecutionLimits, NodeType
from core.providers import GeminiProvider, GeminiSettings, ProviderError


_SMOKE_CASES = (
    ("What is the capital of Japan?", (NodeType.FAST_MODEL,), "Tokyo"),
    ("Calculate (18 + 6) * 3.", (NodeType.CALCULATOR, NodeType.FAST_MODEL), "72"),
    ("According to the employee handbook, how many days of paid annual leave do employees receive?",
     (NodeType.RETRIEVAL, NodeType.FAST_MODEL), "18"),
    ("Compare three migration scenarios, justify a recommendation, and evaluate edge cases. "
     "First estimate downtime for each case, then use the result to rank the options. "
     "The output must include a table and stay under 400 words.",
     (NodeType.ADVANCED_MODEL, NodeType.VERIFIER), None),
)


def _report(result: ExecutionResult) -> None:
    print(json.dumps({
        "prompt": result.prompt,
        "complexity": result.assessment.score,
        "plan": [node.type.value for node in result.plan.nodes],
        "trace": [
            trace.model_dump(mode="json", exclude={"output", "started_at", "completed_at"})
            for trace in result.traces
        ],
        "calculations": result.calculations,
        "retrieved_chunks": [chunk.model_dump() for chunk in result.retrieved_chunks],
        "answer": result.final_response,
        "confidence": result.confidence.model_dump() if result.confidence else None,
        "escalations": [item.model_dump() for item in result.escalations],
        "latency_ms": result.metrics.total_latency_ms,
        "warnings": result.warnings,
    }, ensure_ascii=True))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true", help="Run four live pipeline checks.")
    mode.add_argument("--prompt", help="Run one user-supplied prompt.")
    parser.add_argument("--confidence-threshold", type=float, default=0.70)
    parser.add_argument("--metrics-dir", type=Path, help="Directory for optional metrics JSON records.")
    args = parser.parse_args()
    if not 0 <= args.confidence_threshold <= 1:
        parser.error("--confidence-threshold must be between 0 and 1.")

    limits = ExecutionLimits(confidence_threshold=args.confidence_threshold)
    try:
        provider = GeminiProvider(GeminiSettings.from_env())
    except ProviderError as exc:
        print(f"Gemini [{exc.category}] {exc}")
        return 1
    try:
        engine = ExecutionEngine(provider, metrics_directory=args.metrics_dir)
        if args.prompt is not None:
            if not args.prompt.strip():
                parser.error("--prompt must contain non-whitespace text.")
            result = engine.run(args.prompt, limits)
            _report(result)
            return int(not result.metrics.success or bool(result.errors))

        failures = 0
        for prompt, expected_path, expected_answer in _SMOKE_CASES:
            result = engine.run(prompt, limits)
            _report(result)
            matched_path = tuple(trace.node_type for trace in result.traces
                                 if trace.status == "executed") == expected_path
            matched_answer = expected_answer is None or (
                expected_answer.casefold() in (result.final_response or "").casefold()
            )
            failures += not (matched_path and matched_answer and result.metrics.success and not result.errors)
        print(f"Live smoke checks passed: {len(_SMOKE_CASES) - failures}/{len(_SMOKE_CASES)}")
        return int(bool(failures))
    finally:
        provider.close()


if __name__ == "__main__":
    raise SystemExit(main())
