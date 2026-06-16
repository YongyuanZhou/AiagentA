"""Small path-safety helpers for file and command tools."""

from __future__ import annotations

from pathlib import Path


class PolicyError(ValueError):
    """Raised when a tool request violates the workspace policy."""


class WorkspacePolicy:
    """Restrict file operations to a workspace directory."""

    def __init__(self, workspace: str | Path):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)

    def resolve(self, path: str | Path = ".") -> Path:
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = self.workspace / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.workspace)
        except ValueError as exc:
            raise PolicyError(f"path escapes workspace: {path}") from exc
        return resolved

    def display(self, path: str | Path) -> str:
        resolved = self.resolve(path)
        return str(resolved.relative_to(self.workspace))
