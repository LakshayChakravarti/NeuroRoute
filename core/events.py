"""Structured observations emitted at real execution boundaries."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel


EventKind = Literal[
    "execution_started", "complexity_assessed", "plan_generated", "node_started",
    "node_completed", "node_skipped", "node_failed", "confidence_evaluated",
    "escalation_triggered", "execution_completed", "execution_failed",
    "pipeline_started", "pipeline_finished",
]


class ExecutionEvent(BaseModel):
    execution_id: UUID
    sequence: int
    timestamp: datetime
    type: EventKind
    data: dict[str, Any]


class ExecutionCancelled(Exception):
    """Stop between operations after the observer disconnects."""


class EventEmitter:
    def __init__(self, execution_id: UUID, callback: Callable[[ExecutionEvent], None] | None):
        self.execution_id = execution_id
        self.callback = callback
        self.sequence = 0

    def emit(self, kind: EventKind, **data: Any) -> None:
        if self.callback is not None:
            self.sequence += 1
            self.callback(ExecutionEvent(
                execution_id=self.execution_id, sequence=self.sequence, timestamp=datetime.now(UTC),
                type=kind, data=data,
            ))
