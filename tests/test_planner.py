import pytest
from pydantic import ValidationError

from core.complexity import assess_complexity
from core.planner import ExecutionLimits, ExecutionPlan, NodeType, build_plan


MEDIUM_PROMPT = "Compare rail and road freight for a small warehouse."
COMPLEX_PROMPT = (
    "Compare three migration scenarios, justify a recommendation, and evaluate edge cases. "
    "First estimate downtime for each case, then use the result to rank the options. "
    "The output must include a table and stay under 400 words."
)


def plan_for(prompt, **limits):
    return build_plan(assess_complexity(prompt), ExecutionLimits(**limits))


def test_simple_plan_uses_one_fast_call():
    plan = plan_for("What is the capital of Japan?")
    assert [node.type for node in plan.nodes] == [NodeType.FAST_MODEL]
    assert plan.nodes[0].type.model_role == "fast"


def test_tools_precede_and_feed_the_answer():
    plan = plan_for("Using the invoice report.pdf, calculate 2 * 14.")
    assert [node.type for node in plan.nodes[:3]] == [
        NodeType.RETRIEVAL, NodeType.CALCULATOR, NodeType.FAST_MODEL,
    ]
    assert plan.nodes[2].dependencies == ("retrieve", "calculate")
    assert plan.calculator_expressions == ("2 * 14",)
    assert not plan.should_execute(
        plan.nodes[2], successful_nodes={"retrieve"}, confidence_by_node={},
        model_calls=0, escalations=0,
    )
    assert plan.should_execute(
        plan.nodes[2], successful_nodes={"retrieve", "calculate"}, confidence_by_node={},
        model_calls=0, escalations=0,
    )


def test_complex_plan_uses_advanced_role_and_verifier():
    plan = plan_for(COMPLEX_PROMPT)
    assert [node.type for node in plan.nodes] == [NodeType.ADVANCED_MODEL, NodeType.VERIFIER]
    assert plan.nodes[1].dependencies == ("answer",)
    assert ExecutionPlan.model_validate_json(plan.model_dump_json()) == plan


@pytest.mark.parametrize(("confidence", "expected"), [(0.79, True), (0.8, False), (None, False)])
def test_conditional_escalation(confidence, expected):
    plan = plan_for(MEDIUM_PROMPT, confidence_threshold=0.8)
    escalation = plan.nodes[-1]
    assert escalation.type == NodeType.ADVANCED_MODEL
    assert escalation.condition.kind == "below_confidence"
    assert escalation.condition.source_node_id == "answer"
    confidence_by_node = {"answer": confidence} if confidence is not None else {}
    assert plan.should_execute(
        escalation, successful_nodes={"answer"}, confidence_by_node=confidence_by_node,
        model_calls=1, escalations=0,
    ) is expected


def test_medium_verification_is_the_escalation_confidence_source():
    plan = plan_for(f"{MEDIUM_PROMPT} Verify the result.")
    assert [node.type for node in plan.nodes] == [
        NodeType.FAST_MODEL, NodeType.VERIFIER, NodeType.ADVANCED_MODEL,
    ]
    assert plan.nodes[-1].condition.source_node_id == "verify"
    assert plan.should_execute(
        plan.nodes[-1], successful_nodes={"answer", "verify"},
        confidence_by_node={"answer": 0.95, "verify": 0.45}, model_calls=2, escalations=0,
    )


@pytest.mark.parametrize("limits", [
    {"max_model_calls": 1}, {"max_escalations": 0}, {"confidence_threshold": 0},
])
def test_limits_omit_conditional_nodes(limits):
    plan = plan_for(MEDIUM_PROMPT, **limits)
    assert len(plan.nodes) == 1
    assert plan.notes


def test_call_limit_omits_optional_verifier():
    plan = plan_for(COMPLEX_PROMPT, max_model_calls=1)
    assert [node.type for node in plan.nodes] == [NodeType.ADVANCED_MODEL]
    assert "Verification" in plan.notes[0]


@pytest.mark.parametrize(("model_calls", "escalations"), [(3, 0), (1, 1)])
def test_runtime_limits_block_escalation(model_calls, escalations):
    plan = plan_for(MEDIUM_PROMPT)
    assert not plan.should_execute(
        plan.nodes[-1], successful_nodes={"answer"}, confidence_by_node={"answer": 0.1},
        model_calls=model_calls, escalations=escalations,
    )


@pytest.mark.parametrize(("changes", "message"), [
    ({"id": "answer"}, "unique IDs"),
    ({"order": 3}, "consecutive order"),
    ({"dependencies": ["escalate"]}, "earlier nodes"),
    ({"condition": {"kind": "below_confidence", "source_node_id": "unknown"}}, "confidence dependency"),
])
def test_plan_rejects_invalid_graph(changes, message):
    data = plan_for(MEDIUM_PROMPT).model_dump(mode="json")
    data["nodes"][-1].update(changes)
    with pytest.raises(ValidationError, match=message):
        ExecutionPlan.model_validate(data)


def test_plan_rejects_bypassing_limits():
    data = plan_for(MEDIUM_PROMPT).model_dump(mode="json")
    data["limits"]["max_model_calls"] = 1
    with pytest.raises(ValidationError, match="exceeds"):
        ExecutionPlan.model_validate(data)
