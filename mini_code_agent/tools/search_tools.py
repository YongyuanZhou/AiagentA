"""Text search tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..policy import WorkspacePolicy
from .base import Tool, ToolResult


class SearchTextTool(Tool):
    name = "search_text"
    description = "Search text files for a keyword and return matching lines."
    args_schema = {"path": "relative directory or file path", "keyword": "text to search", "max_matches": "optional integer"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        root = self.policy.resolve(arguments.get("path", "."))
        keyword = str(arguments.get("keyword", ""))
        max_matches = int(arguments.get("max_matches", 50))
        if not keyword:
            return ToolResult(False, "missing required argument: keyword")
        if not root.exists():
            return ToolResult(False, f"path not found: {self.policy.display(root)}")

        paths = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file()]
        matches: list[str] = []
        for path in paths:
            if any(part in {".git", "__pycache__", ".pytest_cache", "logs", ".backups", ".agent_backups"} for part in path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                if keyword in line:
                    rel = path.relative_to(self.policy.workspace).as_posix()
                    matches.append(f"{rel}:{lineno}: {line.strip()}")
                    if len(matches) >= max_matches:
                        return ToolResult(True, "\n".join(matches))
        return ToolResult(True, "\n".join(matches) if matches else "(no matches)")
