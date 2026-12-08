"""Assess routing needs from prompt text without making a model call."""

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ComplexityCategory(StrEnum):
    SIMPLE = "SIMPLE"
    MEDIUM = "MEDIUM"
    COMPLEX = "COMPLEX"


class TaskType(StrEnum):
    FACTUAL = "factual"
    SUMMARIZATION = "summarization"
    MATHEMATICS = "mathematics"
    DOCUMENT_ANALYSIS = "document_analysis"
    REASONING = "reasoning"
    WRITING = "writing"
    GENERAL = "general"


class ScoringSignals(BaseModel):
    model_config = ConfigDict(frozen=True)

    length: int = Field(ge=0, le=15)
    structure: int = Field(ge=0, le=10)
    reasoning: int = Field(ge=0, le=30)
    task_type: int = Field(ge=0, le=10)
    mathematics: int = Field(ge=0, le=12)
    retrieval: int = Field(ge=0, le=14)
    ambiguity: int = Field(ge=0, le=12)
    risk: int = Field(ge=0, le=25)
    constraints: int = Field(ge=0, le=12)
    dependencies: int = Field(ge=0, le=10)

    @property
    def total(self) -> int:
        return min(100, 5 + sum(self.model_dump().values()))


def _category(score: int) -> ComplexityCategory:
    if score >= 60:
        return ComplexityCategory.COMPLEX
    if score >= 30:
        return ComplexityCategory.MEDIUM
    return ComplexityCategory.SIMPLE


class ComplexityAssessment(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: int = Field(ge=0, le=100)
    category: ComplexityCategory
    task_type: TaskType
    requirements: tuple[str, ...]
    signals: ScoringSignals
    reasons: tuple[str, ...] = Field(min_length=1)
    calculator_required: bool
    retrieval_required: bool
    verification_required: bool
    calculator_expressions: tuple[str, ...] = ()

    @model_validator(mode="after")
    def check_consistency(self) -> "ComplexityAssessment":
        if self.score != self.signals.total or self.category != _category(self.score):
            raise ValueError("Score and category must match the scoring signals.")
        if self.calculator_required != bool(self.calculator_expressions):
            raise ValueError("A calculator route requires at least one expression.")
        return self


_REASONING = (
    r"\b(?:compare|contrast|trade[- ]?offs?|pros and cons|evaluate|weigh)\b",
    r"\b(?:justify|defend|prove|counterexamples?|derive)\b",
    r"\b(?:optimi[sz]e|design|diagnose|root cause|recommend|model the impact)\b",
    r"\b(?:scenarios?|sensitivity|assumptions?|edge cases?|alternatives?)\b",
)
_CONSTRAINTS = (
    r"\b(?:must|only|without|avoid|exclude|including|exactly|required)\b",
    r"\b(?:at least|at most|no more than|under|within|limit(?:ed)? to)\b",
    r"\b(?:bullets?|table|json|csv|words?|paragraphs?)\b",
)
_DEPENDENCIES = (
    r"\b(?:first|then|after that|next step|before you|followed by)\b",
    r"\b(?:based on (?:that|those|the result)|using (?:that|those|the result)|depends on)\b",
    r"\b(?:if .{1,100} then|for each|in each case)\b",
)
_DOCUMENT = re.compile(
    r"\b(?:according to|based on|using|from|in|summari[sz]e|review|read)\s+"
    r"(?:the\s+|our\s+|my\s+|this\s+|an?\s+)?"
    r"(?:(?:\w+[-\s]+){0,5})"
    r"(?:handbook|policy|policies|document|report|contract|transcript|manual|file|pdf|attachment|notes)\b"
    r"|\b[\w/-]+\.(?:pdf|txt|md|csv|docx)\b"
)
_DECIMAL = r"(?:\d+(?:\.\d+)?|\.\d+)"
_ARITHMETIC = re.compile(
    rf"(?<![\w.])\(*[ \t]*-?{_DECIMAL}"
    rf"(?:[ \t]*\)*[ \t]*(?:\*\*|[+*/%^×÷−-])[ \t]*\(*[ \t]*-?{_DECIMAL})+\)*"
    r"(?!\w|\.\d)"
)
_PERCENT = re.compile(r"\b(\d+(?:\.\d+)?)\s*%\s+of\s+(\d+(?:\.\d+)?)(?!\w|\.\d)")
_MATH_TASK = re.compile(r"\b(?:calculate|compute|arithmetic|equation|integral|solve for|what is)\b")


def _calculator_expressions(text: str) -> tuple[str, ...]:
    expressions = []
    for match in _ARITHMETIC.finditer(text):
        value = match.group().strip()
        if re.fullmatch(r"\d{4}([-/])\d{1,2}\1\d{1,2}", value):
            continue
        if re.fullmatch(r"\d+-\d+|\d+/\d+/\d+", value) and not (
            _MATH_TASK.search(text) or value == text.rstrip("?.!")
        ):
            continue
        if value.count("(") == value.count(")"):
            expressions.append(value.translate(str.maketrans({"×": "*", "÷": "/", "−": "-", "^": "**"})))
    expressions.extend(f"({percent} / 100) * {amount}" for percent, amount in _PERCENT.findall(text))
    return tuple(dict.fromkeys(expressions))


def assess_complexity(prompt: str) -> ComplexityAssessment:
    text = prompt.strip().casefold()
    if not text:
        raise ValueError("Prompt must contain non-whitespace text.")

    # Score the instruction separately from recognizable inline source material.
    inline_source = re.split(
        r"(?:\n\s*\n|:\s*|\n\s*```)", text, maxsplit=1,
    )
    has_inline_source = (
        len(inline_source) == 2 and bool(inline_source[1].strip())
        and bool(re.search(r"\b(?:summari[sz]e|review|analy[sz]e|extract|translate)\b", inline_source[0]))
        and bool(re.search(r"\b(?:following|this|text|passage|excerpt|below)\b", inline_source[0]))
    )
    instruction = inline_source[0] if has_inline_source else text
    word_count = len(re.findall(r"\b\w+\b", text))
    list_items = len(re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s+\S", instruction))
    question_count = instruction.count("?")
    reasoning_groups = sum(bool(re.search(pattern, instruction)) for pattern in _REASONING)
    constraint_count = sum(len(re.findall(pattern, instruction)) for pattern in _CONSTRAINTS)
    dependency_groups = sum(bool(re.search(pattern, instruction)) for pattern in _DEPENDENCIES)
    expressions = _calculator_expressions(instruction)
    math_requested = bool(expressions) or bool(re.search(
        r"\b(?:calculate|compute|arithmetic|equation|integral|solve for|percentage|percent change)\b",
        instruction,
    ))
    retrieval = not has_inline_source and bool(_DOCUMENT.search(instruction))
    summarize = bool(re.search(r"\b(?:summari[sz]e|summary|tl;dr)\b", instruction))
    risk = bool(re.search(
        r"\b(?:dosage|drug interactions?|medical diagnosis|legal advice|legal liability|"
        r"investment advice|life savings|safety[- ]critical|financial risk)\b", instruction,
    ))
    explicit_verification = bool(re.search(
        r"\b(?:verify|fact[- ]check|double[- ]check|independently check)\b", instruction,
    ))
    vague_reference = not has_inline_source and not retrieval and bool(re.fullmatch(
        r"(?:please\s+|can you\s+)?(?:fix|handle|improve|explain|review|summari[sz]e|do|change|analy[sz]e)"
        r"\s+(?:it|this|that|this thing)(?:\s+for me)?[.!?]*", instruction,
    ))
    vague_goal = word_count <= 7 and bool(re.search(
        r"\b(?:help me|what should i do|make it better|do something)\b", instruction,
    ))
    ambiguous = vague_reference or vague_goal

    if summarize:
        task_type, task_points = TaskType.SUMMARIZATION, 5
    elif retrieval:
        task_type, task_points = TaskType.DOCUMENT_ANALYSIS, 5
    elif math_requested:
        task_type, task_points = TaskType.MATHEMATICS, 5
    elif reasoning_groups:
        task_type, task_points = TaskType.REASONING, 10
    elif re.search(r"\b(?:write|draft|compose|rewrite|translate)\b", instruction):
        task_type, task_points = TaskType.WRITING, 4
    elif re.match(r"(?:what|who|when|where|which|how (?:many|much)|define|name)\b", instruction):
        task_type, task_points = TaskType.FACTUAL, 0
    else:
        task_type, task_points = TaskType.GENERAL, 0

    signals = ScoringSignals(
        length=min(15, word_count // 20 * 3),
        structure=min(10, 3 * max(list_items, question_count - 1, 0)),
        reasoning=min(30, 10 * reasoning_groups + 5) if reasoning_groups else 0,
        task_type=task_points,
        mathematics=(12 if len(expressions) > 1 or not expressions else 8) if math_requested else 0,
        retrieval=14 if retrieval else 0,
        ambiguity=12 if ambiguous else 0,
        risk=25 if risk else 0,
        constraints=min(12, 4 * constraint_count),
        dependencies=min(10, 5 * dependency_groups),
    )
    category = _category(signals.total)
    verification = (
        explicit_verification or risk or
        (category == ComplexityCategory.COMPLEX and (reasoning_groups >= 2 or retrieval or math_requested))
    )
    requirements = []
    reasons = []
    for active, name, reason in (
        (signals.length or signals.structure, "structured_input", "Length or structure adds processing work."),
        (reasoning_groups, "reasoning", "The task calls for comparison, justification or analysis."),
        (math_requested, "mathematics", "The task has a mathematical requirement."),
        (expressions, "calculator", "The prompt contains numeric expressions suitable for a calculator."),
        (retrieval, "retrieval", "The task refers to source material outside the prompt."),
        (ambiguous, "clarification", "The prompt leaves the target or desired outcome unspecified."),
        (risk, "risk_review", "The topic signals potentially consequential decisions."),
        (constraint_count, "constraints", "The prompt includes output or decision constraints."),
        (dependency_groups, "dependencies", "The request links steps or makes them conditional."),
        (verification, "verification", "The task warrants a separate verification step."),
    ):
        if active:
            requirements.append(name)
            reasons.append(reason)
    if not reasons:
        reasons.append(f"The prompt is a direct {task_type.value.replace('_', ' ')} request.")
    return ComplexityAssessment(
        score=signals.total, category=category, task_type=task_type,
        requirements=tuple(requirements), signals=signals, reasons=tuple(reasons),
        calculator_required=bool(expressions), retrieval_required=retrieval,
        verification_required=verification, calculator_expressions=expressions,
    )
