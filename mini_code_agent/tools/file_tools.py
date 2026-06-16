"""File tools for reading, writing, and listing workspace files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..policy import WorkspacePolicy
from .base import Tool, ToolResult


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a UTF-8 text file from the workspace."
    args_schema = {"path": "relative file path"}

    def __init__(self, workspace: str | Path, max_chars: int = 12000):
        self.policy = WorkspacePolicy(workspace)
        self.max_chars = max_chars

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        if not path.exists():
            return ToolResult(False, f"file not found: {self.policy.display(path)}")
        if path.is_dir():
            return ToolResult(False, f"path is a directory: {self.policy.display(path)}")
        text = path.read_text(encoding="utf-8")
        truncated = text[: self.max_chars]
        if len(text) > self.max_chars:
            truncated += f"\n... truncated, {len(text) - self.max_chars} chars omitted ..."
        return ToolResult(True, f"file: {self.policy.display(path)}\n{truncated}")


class WriteFileTool(Tool):
    name = "write_file"
    description = "Write UTF-8 content to a workspace file, creating parent directories if needed."
    args_schema = {"path": "relative file path", "content": "full file content"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        content = arguments.get("content")
        if content is None:
            return ToolResult(False, "missing required argument: content")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(content), encoding="utf-8")
        return ToolResult(True, f"wrote {self.policy.display(path)} ({len(str(content))} chars)")


class ListFilesTool(Tool):
    name = "list_files"
    description = "List files under a workspace directory."
    args_schema = {"path": "relative directory path, default '.'", "max_files": "optional integer, default 80"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", "."))
        max_files = int(arguments.get("max_files", 80))
        if not path.exists():
            return ToolResult(False, f"path not found: {self.policy.display(path)}")
        if path.is_file():
            return ToolResult(True, self.policy.display(path))

        files: list[str] = []
        for child in sorted(path.rglob("*")):
            if any(part in {".git", "__pycache__", ".pytest_cache", "logs"} for part in child.parts):
                continue
            rel = child.relative_to(self.policy.workspace)
            suffix = "/" if child.is_dir() else ""
            files.append(f"{rel.as_posix()}{suffix}")
            if len(files) >= max_files:
                files.append(f"... truncated at {max_files} entries ...")
                break
        return ToolResult(True, "\n".join(files) if files else "(empty)")
