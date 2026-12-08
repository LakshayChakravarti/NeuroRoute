"""Retrieve evidence from a local TXT/Markdown directory."""

import math
import re
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_KNOWLEDGE_BASE = Path(__file__).resolve().parents[1] / "knowledge_base"
_STOP = frozenset(
    "a an and are as at be by can could do does for from how i in is it me my of on or "
    "our should tell than that the their this to was what when where which who will with you "
    "according based using document handbook policy pdf md txt".split()
)


class RetrievedChunk(BaseModel):
    source: str
    chunk_id: str
    text: str
    relevance: float = Field(gt=0)


def terms(text: str) -> set[str]:
    return set(re.findall(r"\b[\w-]+\b", text.casefold())) - _STOP


def retrieve(query: str, directory: Path = DEFAULT_KNOWLEDGE_BASE, *, limit: int = 3) -> list[RetrievedChunk]:
    """Rank bounded passages by IDF-weighted query overlap."""
    query_terms = terms(query)
    if not query_terms or limit < 1:
        return []
    passages: list[tuple[str, str, str, set[str]]] = []
    for path in sorted(directory.glob("*")):
        if path.suffix.lower() not in {".txt", ".md"} or path.is_symlink() or not path.is_file():
            continue
        try:
            with path.open(encoding="utf-8") as source:
                text = source.read(128_001)
        except (OSError, UnicodeError):
            continue
        if len(text) > 128_000:
            continue
        index = 0
        for paragraph in re.split(r"\n\s*\n", text):
            words = paragraph.split()
            for start in range(0, len(words), 120):
                index += 1
                chunk = " ".join(words[start:start + 120])
                passages.append((path.name, f"{path.name}#{index}", chunk, terms(chunk)))

    frequencies = Counter(term for _, _, _, tokens in passages for term in query_terms & tokens)
    results = []
    for source, chunk_id, text, tokens in passages:
        matches = query_terms & tokens
        if not matches:
            continue
        score = sum(1 + math.log((len(passages) + 1) / (frequencies[term] + 1)) for term in sorted(matches))
        results.append(RetrievedChunk(
            source=source, chunk_id=chunk_id, text=text, relevance=round(score / len(query_terms), 4),
        ))
    return sorted(results, key=lambda chunk: (-chunk.relevance, chunk.chunk_id))[:limit]
