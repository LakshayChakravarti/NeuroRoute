"""Local confidence indicators and structured verifier responses."""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from tools.retrieval import RetrievedChunk, terms


class VerifierJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0, le=1, strict=True)
    explanation: str = Field(min_length=1)
    issues: list[str]


class ConfidenceAssessment(BaseModel):
    score: float = Field(ge=0, le=1)
    method: Literal["heuristic", "verifier_model"]
    explanation: str
    issues: tuple[str, ...]
    recommend_escalation: bool


def assess_answer(
    prompt: str,
    answer: str,
    threshold: float,
    calculations: Mapping[str, str],
    evidence: Sequence[RetrievedChunk],
) -> ConfidenceAssessment:
    answer_terms = terms(answer)
    prompt_terms = terms(prompt)
    issues = []
    score = 0.86
    if answer_terms and prompt_terms and not answer_terms & prompt_terms and len(answer_terms) > 3:
        issues.append("The answer has little lexical overlap with the request.")
        score -= 0.12
    if len(answer_terms) <= 3 and re.search(
        r"\b(?:compare|explain|justify|evaluate|design|summari[sz]e)\b", prompt.casefold(),
    ):
        issues.append("The answer is brief for the requested analysis.")
        score -= 0.32
    if re.search(r"\b(?:i (?:do not|don't) know|cannot answer|not enough information|unable to determine)\b",
                 answer.casefold()):
        issues.append("The answer expresses uncertainty or insufficient information.")
        score -= 0.25
    if re.search(r"\b(?:must|include|give|provide|in)\s+(?:a\s+)?table\b", prompt.casefold()):
        if not re.search(r"(?m)^\s*\|.+\|", answer):
            issues.append("The requested table was not detected.")
            score -= 0.18
    if calculations:
        reported = [
            Decimal(match.replace(",", "")) for match in re.findall(
                r"(?<![\w.])-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][+-]?\d{1,3})?(?!\w|\.\d)",
                answer[:20_000],
            )
            if len(match) <= 64
        ]
        if any(Decimal(value) not in reported for value in calculations.values()):
            issues.append("One or more calculator results were not detected in the answer.")
            score -= 0.35
        elif len(calculations) == 1 and reported and reported[-1] != Decimal(next(iter(calculations.values()))):
            issues.append("The final numeric value differs from the calculator result.")
            score -= 0.35
    if evidence:
        supporting_terms = terms(" ".join(chunk.text for chunk in evidence))
        cited = any(chunk.chunk_id in answer or chunk.source in answer for chunk in evidence)
        if not cited or not (answer_terms - prompt_terms) & supporting_terms:
            issues.append("The answer has weak lexical or citation support from the retrieved passages.")
            score -= 0.23
    score = round(max(0.0, score), 2)
    return ConfidenceAssessment(
        score=score, method="heuristic", issues=tuple(issues),
        explanation="Local checks for relevance, task coverage, and agreement with available evidence.",
        recommend_escalation=score < threshold,
    )


def assess_verification(text: str, threshold: float) -> ConfidenceAssessment:
    judgment = VerifierJudgment.model_validate_json(text)
    return ConfidenceAssessment(
        score=judgment.score, method="verifier_model", explanation=judgment.explanation,
        issues=tuple(judgment.issues), recommend_escalation=judgment.score < threshold,
    )
