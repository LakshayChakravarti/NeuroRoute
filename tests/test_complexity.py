import pytest
from pydantic import ValidationError

from core.complexity import ComplexityAssessment, ComplexityCategory, TaskType, assess_complexity


COMPLEX_PROMPT = (
    "Compare three migration scenarios, justify a recommendation, and evaluate edge cases. "
    "First estimate downtime for each case, then use the result to rank the options. "
    "The output must include a table and stay under 400 words."
)


def test_short_factual_prompt():
    assessment = assess_complexity("What is the capital of Japan?")
    assert assessment.category == ComplexityCategory.SIMPLE
    assert assessment.task_type == TaskType.FACTUAL
    assert not assessment.requirements
    assert not assessment.verification_required
    assert assessment.reasons


def test_summarization_uses_supplied_passage():
    assessment = assess_complexity(
        "Summarize the following report in two bullets: The office will reopen in June. "
        "The attached policy was reviewed. The next review is on 2026-12-08."
    )
    assert assessment.task_type == TaskType.SUMMARIZATION
    assert not assessment.retrieval_required
    assert not assessment.calculator_required


@pytest.mark.parametrize(("prompt", "expression"), [
    ("Calculate (18 + 6) * 3.", "(18 + 6) * 3"),
    ("What is 15% of 240?", "(15 / 100) * 240"),
    ("Compute 2**8", "2**8"),
    ("Compute .5 * (9 % 4).", ".5 * (9 % 4)"),
])
def test_numeric_expression(prompt, expression):
    assessment = assess_complexity(prompt)
    assert assessment.task_type == TaskType.MATHEMATICS
    assert assessment.calculator_required
    assert assessment.calculator_expressions == (expression,)


def test_symbolic_mathematics_does_not_schedule_calculator():
    assessment = assess_complexity("Solve for x: x + 5 = 8.")
    assert assessment.task_type == TaskType.MATHEMATICS
    assert not assessment.calculator_required


def test_complex_reasoning_with_constraints_and_dependencies():
    assessment = assess_complexity(COMPLEX_PROMPT)
    assert assessment.category == ComplexityCategory.COMPLEX
    assert assessment.task_type == TaskType.REASONING
    assert assessment.verification_required
    assert assessment.signals.reasoning > 0
    assert assessment.signals.constraints > 0
    assert assessment.signals.dependencies > 0


def test_document_retrieval():
    assessment = assess_complexity("According to the employee handbook, what is the travel policy?")
    assert assessment.task_type == TaskType.DOCUMENT_ANALYSIS
    assert assessment.retrieval_required
    assert "retrieval" in assessment.requirements


def test_ambiguous_input():
    assessment = assess_complexity("Can you fix it?")
    assert "clarification" in assessment.requirements
    assert assessment.signals.ambiguity > 0


def test_task_risk_and_structural_signals():
    assessment = assess_complexity(
        "Review this proposed dosage.\n1. What could go wrong?\n2. What should I check?"
    )
    assert assessment.signals.risk > 0
    assert assessment.signals.structure > 0
    assert assessment.verification_required


@pytest.mark.parametrize("prompt", ["", " \n\t"])
def test_empty_input(prompt):
    with pytest.raises(ValueError, match="non-whitespace"):
        assess_complexity(prompt)


def test_assessment_schema_rejects_inconsistent_score():
    data = assess_complexity("What is the capital of Japan?").model_dump()
    data["score"] = 100
    with pytest.raises(ValidationError, match="match the scoring signals"):
        ComplexityAssessment.model_validate(data)
