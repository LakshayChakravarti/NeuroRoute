"""Versioned public demonstration prompts and deterministic quality checks."""

import re
import unicodedata
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Category = Literal["simple", "medium", "complex", "mathematical", "retrieval"]
Grade = Literal["pass", "fail", "indeterminate"]
RUBRIC = {
    "Relevance": "Answers the specific question.",
    "Completeness": "Covers each requested deliverable.",
    "Constraint satisfaction": "Honors the stated scope, format, and limits.",
    "Technical correctness": "Uses sound facts, logic, and stated assumptions.",
    "Clarity": "Communicates the answer clearly enough to apply or review.",
}


class PromptCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_-]+$")
    prompt: str = Field(min_length=1)
    category: Category
    description: str
    criteria: tuple[str, ...] = Field(min_length=1)
    expected_answer: str | None = None
    check: Literal["city", "number", "days"] | None = None
    evidence: str | None = None

    @model_validator(mode="after")
    def check_reference(self) -> "PromptCase":
        if bool(self.check) != bool(self.expected_answer):
            raise ValueError("Objective checks require an expected answer.")
        if (self.category == "retrieval") != bool(self.evidence):
            raise ValueError("Retrieval cases require a local evidence reference.")
        return self


DATASET = (
    PromptCase(id="capital", category="simple", description="Factual recall",
               prompt="What is the capital of Japan?", expected_answer="Tokyo", check="city",
               criteria=("Correctly names Tokyo as the capital.",)),
    PromptCase(id="distance", category="simple", description="Unit conversion",
               prompt="Convert 2.5 kilometers into meters. Give the result in meters.",
               expected_answer="2500", check="number", criteria=("Reports 2,500 meters.",)),
    PromptCase(id="memory", category="simple", description="Concise explanation",
               prompt="Explain the difference between RAM and storage in two sentences.",
               criteria=("Differentiates volatile working memory from persistent storage.", "Uses two sentences.")),
    PromptCase(id="freight", category="medium", description="Trade-off comparison",
               prompt="Compare rail and road freight for a small warehouse.",
               criteria=("Covers volume, distance, cost, and flexibility.", "Qualifies the recommendation.")),
    PromptCase(id="collections", category="medium", description="Data structure choice",
               prompt="Compare Python dictionaries and lists for looking up inventory records by SKU. "
                      "Explain when to prefer each and show one small example.",
               criteria=("Explains key lookup and positional ordering.", "Gives a valid inventory example.")),
    PromptCase(id="caching", category="medium", description="API design recommendation",
               prompt="Recommend a caching strategy for an API with frequently repeated read requests. "
                      "Explain how expiry and invalidation should work.",
               criteria=("Addresses staleness, invalidation, and cache misses.", "Makes assumptions explicit.")),
    PromptCase(id="migration", category="complex", description="Constrained migration planning",
               prompt="Compare three database migration strategies under downtime, cost and rollback risk constraints. "
                      "First estimate downtime for each strategy, then rank them and justify your recommendation. "
                      "The output must include a table and cover edge cases under 350 words.",
               criteria=("Compares three credible approaches with a ranked table.", "Explains downtime assumptions, "
                         "cost, rollback risk, and edge cases.", "Fits within 350 words.")),
    PromptCase(id="resilience", category="complex", description="Reliable architecture design",
               prompt="Design and justify a fault-tolerant event processing architecture for 100 events per second "
                      "under a 500 ms p95 latency target and a 500 USD monthly budget. First show the data path, "
                      "then evaluate failure scenarios and recovery. The design must include deduplication, retries, "
                      "and a plan to validate latency and costs.",
               criteria=("Explains durability, deduplication and retry behavior.", "Connects design choices to "
                         "budget and latency limits.", "Provides a feasible verification plan.")),
    PromptCase(id="arithmetic", category="mathematical", description="Parenthesized arithmetic",
               prompt="Calculate (18 + 6) * 3. Give the final numeric result.",
               expected_answer="72", check="number", criteria=("Reports 72.",)),
    PromptCase(id="arithmetic_multi", category="mathematical", description="Exponent and multiple operations",
               prompt="Calculate ((48 / 6) + 2 ** 3) * 5 - 14. Give the final numeric result.",
               expected_answer="66", check="number", criteria=("Reports 66.",)),
    PromptCase(id="leave", category="retrieval", description="Handbook fact",
               prompt="According to the fictional employee handbook, how many days of paid annual leave "
                      "do full-time employees receive per calendar year? Cite the source if available.",
               expected_answer="18", check="days", evidence="employee-handbook.md#3",
               criteria=("Reports 18 paid annual leave days per calendar year.", "Identifies the handbook evidence when available.")),
    PromptCase(id="reimbursement", category="retrieval", description="Travel policy deadline",
               prompt="According to the fictional travel and reimbursement policy, within how many calendar days "
                      "after a trip must employees submit reimbursement requests? Cite the source if available.",
               expected_answer="30", check="days", evidence="travel-policy.md#3",
               criteria=("Reports 30 calendar days after travel.", "Identifies the policy evidence when available.")),
)
CASES = {case.id: case for case in DATASET}
QUICK_IDS = ("capital", "freight", "migration", "arithmetic", "leave")


def evaluate(case: PromptCase, answer: str | None) -> tuple[Grade, bool | None]:
    if not answer or case.check is None:
        return "indeterminate", None
    text = unicodedata.normalize("NFKC", answer).casefold()
    citation = case.evidence.casefold() in text if case.evidence else None
    text = re.sub(r"\[?\b[\w.-]+\.(?:md|txt)#\d+\]?", "", text).replace("*", "").replace("`", "")
    if case.check == "city":
        if re.search(r"\b(?:not|isn't|is not)\s+(?:the city of\s+)?tokyo\b", text):
            return "fail", citation
        return ("pass" if re.search(r"\btokyo\b", text) else "fail"), citation
    if case.check == "days":
        numbers = re.findall(r"(?<![\w.-])\d+(?:\.\d+)?(?=\s*(?:calendar\s+)?days?\b)",
                             text.replace(",", ""))
        if not numbers:
            return "indeterminate", citation
        # A qualifying notice period can follow the answer in the same passage.
        numeric = Decimal(numbers[0])
    else:
        numbers = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?!\d|\.\d)", text.replace(",", ""))
        if not numbers:
            return "indeterminate", citation
        numeric = Decimal(numbers[-1])
    return ("pass" if numeric == Decimal(case.expected_answer) else "fail"), citation
