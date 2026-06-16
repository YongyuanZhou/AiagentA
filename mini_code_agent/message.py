"""Message and trace data structures used by the agent."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Message:
    """A simple chat message."""

    role: str
    content: str

    def to_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass
class TraceStep:
    """One ReAct loop record."""

    step: int
    thought: str
    action_name: str | None = None
    action_arguments: dict[str, Any] = field(default_factory=dict)
    observation: str | None = None
    final: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RunTrace:
    """A complete task execution trace."""

    task: str
    started_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    ended_at: str | None = None
    steps: list[TraceStep] = field(default_factory=list)
    final_answer: str | None = None

    def finish(self, final_answer: str) -> None:
        self.ended_at = datetime.now().isoformat(timespec="seconds")
        self.final_answer = final_answer

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "steps": [step.to_dict() for step in self.steps],
            "final_answer": self.final_answer,
        }
