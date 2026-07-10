import shutil
from pathlib import Path

from mini_code_agent.cli import build_agent
from mini_code_agent.config import Config


def test_mock_agent_runs_bugfix_flow(tmp_path: Path):
    source = Path(__file__).parents[1] / "examples" / "buggy_project"
    work = tmp_path / "buggy_project"
    shutil.copytree(source, work)

    config = Config.from_env(work)
    config.llm_mode = "mock"
    config.logs_dir = work / "logs"
    config.max_steps = 8
    agent = build_agent(work, config)

    answer = agent.run("修复 calculator.py 中的 bug，并运行 pytest")

    assert "pytest" in answer
    assert agent.last_trace_path is not None
    assert agent.last_trace_path.exists()
    assert "division by zero" in (work / "calculator.py").read_text(encoding="utf-8")
