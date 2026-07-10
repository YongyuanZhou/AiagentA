"""Backup and restore tools for workspace files.

Provides BackupFileTool, RestoreFileTool, and ListBackupsTool
for creating and managing timestamped file backups.

Backup storage structure:
  .backups/<relative_file_path>/<timestamp>.bak
Example:
  .backups/text_tools.py/20260708_143000.bak
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

from ..policy import WorkspacePolicy
from .base import Tool, ToolResult


def _backup_dir(policy: WorkspacePolicy, path: Path) -> Path:
    """Get the backup directory that mirrors a given resolved file path."""
    rel = policy.display(path)  # e.g. "src/foo.py"
    return policy.workspace / ".backups" / rel


class BackupFileTool(Tool):
    """Create a timestamped backup of a workspace file."""

    name = "backup_file"
    description = (
        "Create a timestamped backup copy of a workspace file "
        "under .backups/<path>/<timestamp>.bak. "
        "Keeps at most 20 backups per file (oldest auto-removed). "
        "Returns the backup path."
    )
    args_schema = {"path": "relative file path to back up"}

    def __init__(self, workspace: str | Path, max_backups: int = 20):
        self.policy = WorkspacePolicy(workspace)
        self.max_backups = max_backups

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        if not path.exists():
            return ToolResult(False, f"file not found: {self.policy.display(path)}")
        if path.is_dir():
            return ToolResult(False, f"path is a directory: {self.policy.display(path)}")

        backup_folder = _backup_dir(self.policy, path)
        backup_folder.mkdir(parents=True, exist_ok=True)

        # Remove oldest backups exceeding the limit
        existing = sorted(f for f in backup_folder.iterdir() if f.suffix == ".bak")
        while len(existing) >= self.max_backups:
            existing[0].unlink()
            existing.pop(0)

        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        backup_path = backup_folder / f"{ts}.bak"

        backup_path.write_bytes(path.read_bytes())
        return ToolResult(
            True,
            f"backup created: {self.policy.display(backup_path)} "
            f"({backup_path.stat().st_size} bytes)",
        )


class RestoreFileTool(Tool):
    """Restore a workspace file from a previous backup."""

    name = "restore_file"
    description = (
        "Restore a workspace file from a backup. "
        "Provide the file path and the backup filename (from list_backups). "
        "Use backup='latest' to restore from the most recent backup. "
        "The backup content overwrites the current file."
    )
    args_schema = {
        "path": "relative file path to restore",
        "backup": "backup filename, e.g. '20260708_143000.bak', or 'latest' for newest",
    }

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        backup_name = arguments.get("backup", "")

        if not backup_name:
            return ToolResult(False, "missing required argument: backup")

        backup_folder = _backup_dir(self.policy, path)
        backups = self._list_backup_names(backup_folder)

        if not backups:
            return ToolResult(False, f"no backups found for {self.policy.display(path)}")

        # Resolve 'latest' to the newest backup filename
        if backup_name == "latest":
            backup_name = backups[-1]

        backup_path = backup_folder / backup_name
        if not backup_path.exists():
            avail_str = ", ".join(backups) if backups else "(none)"
            return ToolResult(
                False,
                f"backup not found: {backup_name}\n"
                f"available backups for {self.policy.display(path)}: {avail_str}",
            )

        # Auto-backup the current file before overwriting (safety net)
        auto_backup_msg = ""
        if path.exists():
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            pre_restore = backup_folder / f"{ts}_pre_restore.bak"
            backup_folder.mkdir(parents=True, exist_ok=True)
            pre_restore.write_bytes(path.read_bytes())
            auto_backup_msg = (
                f" (current version auto-backed up as {pre_restore.name})"
            )

        content = backup_path.read_bytes()
        path.write_bytes(content)
        return ToolResult(
            True,
            f"restored {self.policy.display(path)} from {backup_name}"
            f" ({len(content)} bytes){auto_backup_msg}",
        )

    def _list_backup_names(self, folder: Path) -> list[str]:
        if not folder.exists():
            return []
        return sorted(f.name for f in folder.iterdir() if f.suffix == ".bak")


class ListBackupsTool(Tool):
    """List all timestamped backups for a given workspace file."""

    name = "list_backups"
    description = (
        "List all available backups for a workspace file, "
        "sorted from oldest to newest. "
        "Shows filename, timestamp, and size."
    )
    args_schema = {"path": "relative file path to list backups for"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        backup_folder = _backup_dir(self.policy, path)

        if not backup_folder.exists():
            return ToolResult(True, f"no backups found for {self.policy.display(path)}")

        backups: list[Path] = sorted(
            f for f in backup_folder.iterdir() if f.suffix == ".bak"
        )

        if not backups:
            return ToolResult(True, f"no backups found for {self.policy.display(path)}")

        lines: list[str] = []
        lines.append(f"Backups for {self.policy.display(path)}:")
        lines.append(f"{'Filename':<24} {'Size':>8}  {'Timestamp'}")
        lines.append("-" * 60)
        for b in backups:
            size = b.stat().st_size
            ts = b.stem  # filename without .bak suffix
            lines.append(f"{b.name:<24} {size:>8}  {ts}")
        lines.append(f"\nTotal: {len(backups)} backup(s)")
        return ToolResult(True, "\n".join(lines))
