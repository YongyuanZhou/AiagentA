"""Standard-library smoke tests.

Run:
    python tests/smoke_test.py

This exists because teaching environments may not have pytest installed yet.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mini_code_agent.cli import build_agent
from mini_code_agent.config import Config
from mini_code_agent.tools import ReadFileTool, WriteFileTool


def test_file_roundtrip() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        writer = WriteFileTool(workspace)
        reader = ReadFileTool(workspace)
        assert writer.run({"path": "hello.py", "content": "print('hi')\n"}).ok
        assert "print" in reader.run({"path": "hello.py"}).output


def test_mock_agent() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp) / "buggy_project"
        shutil.copytree(ROOT / "examples" / "buggy_project", workspace)
        config = Config.from_env(workspace)
        config.llm_mode = "mock"
        config.logs_dir = workspace / "logs"
        config.max_steps = 8
        agent = build_agent(workspace, config)
        answer = agent.run("修复 calculator.py 中的 bug，并运行 pytest")
        assert "pytest" in answer
        assert "division by zero" in (workspace / "calculator.py").read_text(encoding="utf-8")
        assert agent.last_trace_path and agent.last_trace_path.exists()


def test_example_projects_are_intentionally_failing_or_valid() -> None:
    projects = [
        ROOT / "examples" / "buggy_project",
        ROOT / "examples" / "text_tools_project",
        ROOT / "examples" / "todo_project",
        ROOT / "examples" / "grades_project",
    ]
    for project in projects:
        assert project.exists(), project
        py_files = list(project.rglob("*.py"))
        assert py_files, project
        result = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", str(project)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        assert result.returncode == 0, result.stdout


if __name__ == "__main__":
    test_file_roundtrip()
    test_mock_agent()
    test_example_projects_are_intentionally_failing_or_valid()
    print("smoke tests passed")
