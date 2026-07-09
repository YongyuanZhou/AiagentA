"""Diff tool for comparing workspace files with their backups.

Provides ShowDiffTool to display unified diffs between the current
file content and a backup, or between two backups.
"""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from ..policy import WorkspacePolicy
from .backup_tools import _backup_dir
from .base import Tool, ToolResult


class ShowDiffTool(Tool):
    """Show a unified diff between the current file and a backup."""

    name = "show_diff"
    description = (
        "Show unified diff between the current version of a file "
        "and one of its backups. Lines starting with '+' are new, "
        "'-' are removed. Provide path and backup filename, "
        "or use backup='latest' for the most recent backup."
    )
    args_schema = {
        "path": "relative file path",
        "backup": "backup filename, e.g. '20260708_143000.bak', or 'latest' for newest",
    }

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        backup_name = arguments.get("backup", "")

        if not backup_name:
            return ToolResult(False, "missing required argument: backup")

        if not path.exists():
            return ToolResult(False, f"file not found: {self.policy.display(path)}")

        # Resolve 'latest' — find the newest .bak file
        if backup_name == "latest":
            backup_folder = _backup_dir(self.policy, path)
            backups = sorted(f for f in backup_folder.iterdir() if f.suffix == ".bak")
            if not backups:
                return ToolResult(False, f"no backups found for {self.policy.display(path)}")
            backup_path = backups[-1]
            backup_name = backup_path.name
        else:
            backup_path = _backup_dir(self.policy, path) / backup_name
            if not backup_path.exists():
                return ToolResult(False, f"backup not found: {backup_name}")

        # Read both versions
        current_text = self._read_text(path)
        backup_text = self._read_text(backup_path)

        # Generate unified diff
        rel = self.policy.display(path)
        diff_lines = list(
            difflib.unified_diff(
                backup_text.splitlines(keepends=True),
                current_text.splitlines(keepends=True),
                fromfile=f"{rel} (backup: {backup_name})",
                tofile=f"{rel} (current)",
            )
        )

        if not diff_lines:
            return ToolResult(True, f"No differences between current file and backup {backup_name}")

        # Truncate if too long
        max_lines = 300
        if len(diff_lines) > max_lines:
            diff_lines = diff_lines[:max_lines]
            diff_lines.append(f"... diff truncated at {max_lines} lines ...\n")

        output = "".join(diff_lines)
        return ToolResult(True, output)

    def _read_text(self, path: Path) -> str:
        """Read text, trying UTF-8 first, then falling back to latin-1."""
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return path.read_text(encoding="latin-1")
