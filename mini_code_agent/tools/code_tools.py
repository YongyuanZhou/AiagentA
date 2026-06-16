"""Tools for running Python code and pytest."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
from typing import Any

from ..policy import WorkspacePolicy
from .base import Tool, ToolResult


class _CommandMixin:
    def _run_command(self, command: list[str], cwd: Path, timeout: int) -> ToolResult:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
        output = proc.stdout.strip()
        if len(output) > 12000:
            output = output[:12000] + "\n... truncated ..."
        status = f"exit_code={proc.returncode}"
        return ToolResult(proc.returncode == 0, f"{status}\n{output}")


class RunPythonTool(Tool, _CommandMixin):
    name = "run_python"
    description = "Run a Python file inside the workspace."
    args_schema = {"path": "relative Python file path", "timeout": "optional seconds, default 20"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", ""))
        timeout = int(arguments.get("timeout", 20))
        if not path.exists():
            return ToolResult(False, f"file not found: {self.policy.display(path)}")
        if path.suffix != ".py":
            return ToolResult(False, "run_python only accepts .py files")
        return self._run_command([sys.executable, str(path)], cwd=self.policy.workspace, timeout=timeout)


class RunPytestTool(Tool, _CommandMixin):
    name = "run_pytest"
    description = "Run pytest on a workspace path."
    args_schema = {"path": "relative path, default '.'", "timeout": "optional seconds, default 30"}

    def __init__(self, workspace: str | Path):
        self.policy = WorkspacePolicy(workspace)

    def run(self, arguments: dict[str, Any]) -> ToolResult:
        path = self.policy.resolve(arguments.get("path", "."))
        timeout = int(arguments.get("timeout", 30))
        if not path.exists():
            return ToolResult(False, f"path not found: {self.policy.display(path)}")
        result = self._run_command([sys.executable, "-m", "pytest", str(path)], cwd=self.policy.workspace, timeout=timeout)
        if not result.ok and "No module named pytest" in result.output:
            return ToolResult(
                False,
                result.output
                + "\npytest is not installed. Install dependencies with: pip install -r requirements.txt",
            )
        return result
