"""Tool registry and dispatcher."""

from __future__ import annotations

from .base import Tool, ToolResult


class ToolRegistry:
    """Register tools and execute them by name."""

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not tool.name:
            raise ValueError("tool.name must not be empty")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def specs(self) -> list[dict]:
        return [tool.spec() for tool in self._tools.values()]

    def describe(self) -> str:
        lines: list[str] = []
        for tool in self._tools.values():
            lines.append(f"- {tool.name}: {tool.description}")
            lines.append(f"  args_schema: {tool.args_schema}")
        return "\n".join(lines)

    def run(self, name: str, arguments: dict) -> ToolResult:
        tool = self.get(name)
        if tool is None:
            return ToolResult(False, f"unknown tool: {name}. available: {', '.join(self.names())}")
        try:
            return tool.run(arguments or {})
        except Exception as exc:
            return ToolResult(False, f"{type(exc).__name__}: {exc}")
