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
        raw_path = arguments.get("path", "")
        if not raw_path:
            return ToolResult(False, "missing required argument: path（请指定要读取的文件路径）")
        path = self.policy.resolve(raw_path)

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
        raw_path = arguments.get("path", "")
        if not raw_path:
            return ToolResult(False, "missing required argument: path（请指定要写入的文件路径）")
        path = self.policy.resolve(raw_path)
        content = arguments.get("content")
        if content is None:
            return ToolResult(False, "missing required argument: content")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(content), encoding="utf-8")
        return ToolResult(True, f"wrote {self.policy.display(path)} ({len(str(content))} chars)")


class EditFileTool(Tool):
    """Make a precise, surgical edit to a workspace file by replacing a matched string.

    This is the preferred tool for modifying existing files — use it instead of
    write_file whenever you only need to change a few lines.  The tool replaces
    the *first* occurrence of ``old`` with ``new`` and reports where the change
    was made so you can verify correctness.
    """

    name = "edit_file"
    description = (
        "Make a precise edit to a workspace file by replacing old text with new text. "
        "The old string must match exactly (including whitespace and indentation) "
        "and MUST be unique — if it appears multiple times or not at all, the edit "
        "is rejected so you can narrow the match. Copy the exact text from read_file "
        "output to build the old string."
    )
    args_schema = {
        "path": "relative file path to edit",
        "old": "exact text to find and replace (must be unique in the file)",
        "new": "replacement text (use empty string '' to delete)",
    }

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        raw_path = arguments.get("path", "")
        if not raw_path:
            return ToolResult(False, "missing required argument: path（请指定要编辑的文件路径）")
        path = self.policy.resolve(raw_path)
        old = arguments.get("old")
        new = arguments.get("new")

        # ── validate inputs ──────────────────────────────────────
        if not old and old != "":
            return ToolResult(False, "missing required argument: old")
        if new is None:
            return ToolResult(False, "missing required argument: new")

        old = str(old)
        new = str(new)

        if not old:
            return ToolResult(False, "old must be non-empty — cannot replace nothing")

        if not path.exists():
            return ToolResult(False, f"file not found: {self.policy.display(path)}")
        if path.is_dir():
            return ToolResult(False, f"path is a directory: {self.policy.display(path)}")

        text = path.read_text(encoding="utf-8")

        # ── uniqueness check ─────────────────────────────────────
        count = text.count(old)
        if count == 0:
            return ToolResult(
                False,
                f"old string not found in {self.policy.display(path)}.\n"
                f"Tip: use read_file to copy the exact text you want to replace, "
                f"including correct indentation and surrounding lines for uniqueness.",
            )
        if count > 1:
            return ToolResult(
                False,
                f"old string appears {count} times in {self.policy.display(path)}.\n"
                f"Include more surrounding context lines in 'old' to make it unique.",
            )

        # ── no-op guard: old == new would silently do nothing ──────
        if old == new:
            return ToolResult(
                False,
                f"old and new are identical — the edit would be a no-op.\n"
                f"  old: {old!r}\n"
                f"  new: {new!r}\n"
                f"If you intended to change something, make sure the 'new' value differs "
                f"from 'old' (e.g. fix case: `false` → `False`, `true` → `True`).",
            )

        # ── perform the edit ──────────────────────────────────────
        new_text = text.replace(old, new, 1)

        # ── build a human-readable preview ───────────────────────
        old_lines = old.splitlines()
        new_lines = new.splitlines() if new else [""]
        preview = self._format_preview(text, old, new, path)

        path.write_text(new_text, encoding="utf-8")
        return ToolResult(
            True,
            f"edited {self.policy.display(path)}\n"
            f"replaced {len(old_lines)} line(s) with {len(new_lines)} line(s)\n"
            f"preview:\n{preview}",
        )

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    def _format_preview(
        self, text: str, old: str, new: str, path: Path
    ) -> str:
        """Build a compact side-by-side preview of the edit."""
        pos = text.index(old)
        line_no = text[:pos].count("\n") + 1
        display = self.policy.display(path)

        old_preview = old.strip()
        new_preview = new.strip() if new else "(deleted)"
        if "\n" in old_preview or len(old_preview) > 120:
            old_preview = old_preview[:120] + "..."
        if "\n" in new_preview or len(new_preview) > 120:
            new_preview = new_preview[:120] + "..."

        return (
            f"  {display}:{line_no}\n"
            f"  - {old_preview}\n"
            f"  + {new_preview}"
        )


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
            if any(part in {".git", "__pycache__", ".pytest_cache", "logs", ".backups", ".agent_backups"} for part in child.parts):
                continue
            rel = child.relative_to(self.policy.workspace)
            suffix = "/" if child.is_dir() else ""
            files.append(f"{rel.as_posix()}{suffix}")
            if len(files) >= max_files:
                files.append(f"... truncated at {max_files} entries ...")
                break
        return ToolResult(True, "\n".join(files) if files else "(empty)")
