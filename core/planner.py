"""Build validated execution plans from local complexity assessments."""

from collections.abc import Collection, Mapping
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.complexity import ComplexityAssessment, ComplexityCategory


class NodeType(StrEnum):
    FAST_MODEL = "FAST_MODEL"
    ADVANCED_MODEL = "ADVANCED_MODEL"
    CALCULATOR = "CALCULATOR"
    RETRIEVAL = "RETRIEVAL"
    VERIFIER = "VERIFIER"

    @property
    def model_role(self) -> Literal["fast", "advanced", "verifier"] | None:
        return _MODEL_ROLES.get(self)


_MODEL_ROLES = {
    NodeType.FAST_MODEL: "fast",
    NodeType.ADVANCED_MODEL: "advanced",
    NodeType.VERIFIER: "verifier",
}


class ExecutionLimits(BaseModel):
    model_config = ConfigDict(frozen=True)

    confidence_threshold: float = Field(default=0.7, ge=0, le=1)
    max_model_calls: int = Field(default=3, ge=1, strict=True)
    max_escalations: int = Field(default=1, ge=0, strict=True)


class PolicyName(StrEnum):
    SPEED = "speed"
    BALANCED = "balanced"
    QUALITY = "quality"
    BUDGET = "budget"


class RoutingPolicy(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: PolicyName
    label: str
    priority: str
    limits: ExecutionLimits
    prefer_fast_when_low_risk: bool = False
    verify_involved: bool = False
    verification: str
    escalation: str


POLICIES = {
    policy.name: policy for policy in (
        RoutingPolicy(name=PolicyName.SPEED, label="Speed First", priority="Prefer a fast first answer.",
                      limits=ExecutionLimits(max_model_calls=2, max_escalations=0),
                      prefer_fast_when_low_risk=True, verification="When assessment calls for it",
                      escalation="Disabled"),
        RoutingPolicy(name=PolicyName.BALANCED, label="Balanced", priority="Preserve the default routing trade-offs.",
                      limits=ExecutionLimits(), verification="When assessment calls for it",
                      escalation="One conditional refinement for medium tasks"),
        RoutingPolicy(name=PolicyName.QUALITY, label="Quality First", priority="Spend more of the call budget on review.",
                      limits=ExecutionLimits(confidence_threshold=0.9), verify_involved=True,
                      verification="Medium and complex tasks, plus assessment requirements",
                      escalation="One conditional refinement for medium tasks"),
        RoutingPolicy(name=PolicyName.BUDGET, label="Budget First", priority="Cap model usage at one attempt.",
                      limits=ExecutionLimits(max_model_calls=1, max_escalations=0),
                      verification="Unavailable within one call", escalation="Disabled"),
    )
}


class AlwaysCondition(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["always"] = "always"


class BelowConfidenceCondition(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: Literal["below_confidence"] = "below_confidence"
    source_node_id: str = Field(min_length=1)


class PlanNode(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    type: NodeType
    order: int = Field(ge=1)
    dependencies: tuple[str, ...] = ()
    reason: str = Field(min_length=1)
    condition: AlwaysCondition | BelowConfidenceCondition = Field(discriminator="kind")

    @property
    def is_escalation(self) -> bool:
        return self.condition.kind == "below_confidence"


class ExecutionPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    nodes: tuple[PlanNode, ...] = Field(min_length=1)
    limits: ExecutionLimits
    calculator_expressions: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    policy: RoutingPolicy | None = None

    @model_validator(mode="after")
    def validate_graph(self) -> "ExecutionPlan":
        if self.policy is not None and self.policy.limits != self.limits:
            raise ValueError("Policy and execution limits must agree.")
        prior: dict[str, PlanNode] = {}
        for order, node in enumerate(self.nodes, start=1):
            if node.order != order or node.id in prior:
                raise ValueError("Nodes must have consecutive order and unique IDs.")
            if len(set(node.dependencies)) != len(node.dependencies) or not all(
                dependency in prior for dependency in node.dependencies
            ):
                raise ValueError("Dependencies must be unique IDs of earlier nodes.")
            if isinstance(node.condition, BelowConfidenceCondition):
                source = node.condition.source_node_id
                if node.type != NodeType.ADVANCED_MODEL or source not in node.dependencies:
                    raise ValueError("Escalation requires an advanced node and a confidence dependency.")
                if prior[source].type.model_role is None:
                    raise ValueError("Confidence must come from a model or verifier node.")
            if node.type == NodeType.VERIFIER and not any(
                prior[dependency].type in (NodeType.FAST_MODEL, NodeType.ADVANCED_MODEL)
                for dependency in node.dependencies
            ):
                raise ValueError("Verification requires an answer node dependency.")
            prior[node.id] = node

        model_calls = sum(node.type.model_role is not None for node in self.nodes)
        escalations = sum(node.is_escalation for node in self.nodes)
        if model_calls > self.limits.max_model_calls or escalations > self.limits.max_escalations:
            raise ValueError("The plan exceeds its execution limits.")
        if not any(
            node.type in (NodeType.FAST_MODEL, NodeType.ADVANCED_MODEL) and not node.is_escalation
            for node in self.nodes
        ):
            raise ValueError("The plan requires a primary answer node.")
        if bool(self.calculator_expressions) != any(node.type == NodeType.CALCULATOR for node in self.nodes):
            raise ValueError("Calculator nodes require calculator expressions.")
        return self

    def should_execute(
        self,
        node: PlanNode,
        *,
        successful_nodes: Collection[str],
        confidence_by_node: Mapping[str, float],
        model_calls: int,
        escalations: int,
    ) -> bool:
        """Check an ordered node against dependency results, confidence and attempt counts."""
        if not all(dependency in successful_nodes for dependency in node.dependencies):
            return False
        if node.type.model_role is not None and model_calls >= self.limits.max_model_calls:
            return False
        if isinstance(node.condition, BelowConfidenceCondition):
            confidence = confidence_by_node.get(node.condition.source_node_id)
            return (
                escalations < self.limits.max_escalations
                and confidence is not None
                and 0 <= confidence < self.limits.confidence_threshold
            )
        return True


def build_plan(
    assessment: ComplexityAssessment, limits: ExecutionLimits | None = None,
    *, policy: RoutingPolicy | None = None,
) -> ExecutionPlan:
    if limits is not None and policy is not None:
        raise ValueError("Use either execution limits or a routing policy.")
    limits = policy.limits if policy is not None else limits or ExecutionLimits()
    nodes: list[PlanNode] = []
    notes: list[str] = []

    def add(
        node_id: str, node_type: NodeType, reason: str, dependencies: tuple[str, ...] = (),
        condition: AlwaysCondition | BelowConfidenceCondition = AlwaysCondition(),
    ) -> None:
        nodes.append(PlanNode(
            id=node_id, type=node_type, order=len(nodes) + 1, dependencies=dependencies,
            reason=reason, condition=condition,
        ))

    if assessment.retrieval_required:
        add("retrieve", NodeType.RETRIEVAL, "Find source material referenced by the prompt.")
    if assessment.calculator_required:
        add("calculate", NodeType.CALCULATOR, "Evaluate the numeric expressions for the answer.")

    tool_ids = tuple(node.id for node in nodes)
    complex_task = assessment.category == ComplexityCategory.COMPLEX
    prefer_fast = bool(policy and policy.prefer_fast_when_low_risk and not assessment.signals.risk)
    if complex_task and not prefer_fast:
        add("answer", NodeType.ADVANCED_MODEL, "Use the configured advanced role for this complex task.", tool_ids)
    else:
        reason = ("Speed First selects the fast role for this low-risk task."
                  if complex_task else "Use the configured fast role for the initial answer.")
        add("answer", NodeType.FAST_MODEL, reason, tool_ids)

    remaining_calls = limits.max_model_calls - 1
    confidence_source = "answer"
    extra_verification = bool(policy and policy.verify_involved and assessment.category != ComplexityCategory.SIMPLE)
    if assessment.verification_required or extra_verification:
        if remaining_calls:
            add("verify", NodeType.VERIFIER, "Review the initial answer using the configured verifier role.",
                ("answer",))
            remaining_calls -= 1
            confidence_source = "verify"
        else:
            notes.append("Verification was requested but the model-call limit leaves no verifier slot.")

    if assessment.category == ComplexityCategory.MEDIUM:
        if limits.max_escalations and remaining_calls and limits.confidence_threshold > 0:
            escalation_dependencies = (*tool_ids, "answer")
            if confidence_source == "verify":
                escalation_dependencies += ("verify",)
            add(
                "escalate", NodeType.ADVANCED_MODEL,
                "Use the configured advanced role when confidence is below the threshold.",
                escalation_dependencies, BelowConfidenceCondition(source_node_id=confidence_source),
            )
        else:
            notes.append("Conditional escalation is disabled by the execution limits.")

    return ExecutionPlan(
        nodes=tuple(nodes), limits=limits, calculator_expressions=assessment.calculator_expressions,
        notes=tuple(notes), policy=policy,
    )
