"""Tool base classes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ToolResult:
    """Result returned by every tool."""

    ok: bool
    output: str

    def to_observation(self) -> str:
        status = "OK" if self.ok else "ERROR"
        return f"{status}: {self.output}"


class Tool:
    """Base class for tools.

    Subclasses should set name, description, args_schema, and implement run().
    args_schema is intentionally a plain dict so students can inspect and edit it
    without learning a validation framework first.
    """

    name: str = ""
    description: str = ""
    args_schema: dict[str, Any] = {}

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        raise NotImplementedError

    def spec(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "args_schema": self.args_schema,
        }
