import json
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


# ---------------------------------------------------------------------------
# JSON 解析失败重试
# ---------------------------------------------------------------------------

def test_parse_json_invalid_returns_parse_error():
    """非法 JSON 应返回 __parse_error__，而不是假装 final。"""
    from mini_code_agent.agent.react_agent_new import ReActCodeAgent
    from mini_code_agent.logger import TraceLogger

    cfg = Config.from_env(".")
    cfg.llm_mode = "mock"
    cfg.logs_dir = Path(".")
    agent = ReActCodeAgent(
        llm=build_agent(".", cfg).llm,
        registry=build_agent(".", cfg).registry,
        logger=TraceLogger(cfg.logs_dir),
        max_steps=3,
    )

    # 纯文本 → 解析失败
    result = agent._parse_json("这不是 JSON")
    assert "__parse_error__" in result

    # 不完整的 JSON → 解析失败
    result = agent._parse_json('{"action": {"name": "read_file"}')
    assert "__parse_error__" in result

    # 合法 JSON 正常返回
    result = agent._parse_json('{"final": "ok"}')
    assert result == {"final": "ok"}

    # 带围栏也能正确解析
    result = agent._parse_json('```json\n{"final": "ok"}\n```')
    assert result == {"final": "ok"}


# ---------------------------------------------------------------------------
# 工具调用错误恢复（observation 包含 args_schema）
# ---------------------------------------------------------------------------

def test_tool_error_includes_schema_hint(tmp_path):
    """工具调用失败时 observation 附带 args_schema，引导 LLM 重试。"""
    work = tmp_path / "ws"
    work.mkdir()
    (work / "target.py").write_text("x = 1\n")

    from mini_code_agent.agent.react_agent_new import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.logger import TraceLogger

    cfg = Config.from_env(work)
    cfg.llm_mode = "mock"
    cfg.logs_dir = work / "logs"

    logger = TraceLogger(cfg.logs_dir)
    registry = build_agent(work, cfg).registry

    # mock LLM：返回缺参数的 edit_file
    class _MockLLM:
        def __init__(self, cfg):
            self.cfg = cfg
        def chat(self, _):
            return json.dumps({
                "thought": "测试缺参",
                "action": {"name": "edit_file", "arguments": {"path": "target.py"}},
            })

    agent = ReActCodeAgent(llm=_MockLLM(cfg), registry=registry, logger=logger, max_steps=3)
    answer = agent.run("测试工具错误恢复")

    assert agent.last_trace is not None
    # 至少有一轮 step 的 observation 包含 "期望参数"
    has_schema_hint = any(
        "期望参数" in (s.observation or "")
        for s in agent.last_trace.steps
    )
    assert has_schema_hint, "工具失败时应输出期望参数信息"


def test_tool_error_stays_in_scratchpad(tmp_path):
    """工具失败后 agent 能继续下一轮（不退化为 final）。"""
    work = tmp_path / "ws2"
    work.mkdir()
    (work / "app.py").write_text("y = 2\n")

    from mini_code_agent.agent.react_agent_new import ReActCodeAgent
    from mini_code_agent.logger import TraceLogger

    cfg = Config.from_env(work)
    cfg.llm_mode = "mock"
    cfg.logs_dir = work / "logs"

    logger = TraceLogger(cfg.logs_dir)
    registry = build_agent(work, cfg).registry

    # 第一轮缺参失败，第二轮给合法的 action
    state = {"call_count": 0}

    class _MockLLM:
        def __init__(self, cfg):
            self.cfg = cfg
        def chat(self, _msgs):
            state["call_count"] += 1
            if state["call_count"] == 1:
                return json.dumps({
                    "thought": "缺参尝试",
                    "action": {"name": "edit_file", "arguments": {"path": "app.py"}},
                })
            return json.dumps({
                "final": "第二次调用成功完成",
            })

    agent = ReActCodeAgent(llm=_MockLLM(cfg), registry=registry, logger=logger, max_steps=5)
    agent.run("测试工具恢复")

    assert state["call_count"] >= 2, "工具失败后应再调用 LLM"
    # 第一步的 observation 应包含 schema 提示
    assert agent.last_trace is not None
    step1 = agent.last_trace.steps[0]
    assert step1.observation is not None
    assert "期望参数" in step1.observation or "工具调用失败" in step1.observation


# ---------------------------------------------------------------------------
# Markdown 轨迹导出
# ---------------------------------------------------------------------------

def test_agent_markdown_trace(tmp_path):
    """log_format='md' 应生成 .md 轨迹文件，包含可读的 Markdown 格式。"""
    source = Path(__file__).parents[1] / "examples" / "buggy_project"
    work = tmp_path / "buggy_project"
    shutil.copytree(source, work)

    from mini_code_agent.agent.react_agent_new import ReActCodeAgent
    from mini_code_agent.logger import TraceLogger

    cfg = Config.from_env(work)
    cfg.llm_mode = "mock"
    cfg.logs_dir = work / "logs"
    cfg.max_steps = 8

    logger = TraceLogger(cfg.logs_dir)
    registry = build_agent(work, cfg).registry
    llm = build_agent(work, cfg).llm

    agent = ReActCodeAgent(
        llm=llm,
        registry=registry,
        logger=logger,
        max_steps=cfg.max_steps,
        log_format="md",
    )

    agent.run("修复 calculator.py 中的 bug，并运行 pytest")

    assert agent.last_trace_path is not None
    assert agent.last_trace_path.suffix == ".md"
    assert agent.last_trace_path.exists()

    content = agent.last_trace_path.read_text(encoding="utf-8")
    assert "# CodeAgent Trace" in content
    assert "## Step" in content
    assert "## Final Answer" in content


def test_agent_default_trace_is_json(tmp_path):
    """默认 log_format 应生成 .json 轨迹。"""
    source = Path(__file__).parents[1] / "examples" / "buggy_project"
    work = tmp_path / "buggy_project_json"
    shutil.copytree(source, work)

    config = Config.from_env(work)
    config.llm_mode = "mock"
    config.logs_dir = work / "logs"
    config.max_steps = 8
    agent = build_agent(work, config)

    agent.run("修复 calculator.py 中的 bug，并运行 pytest")

    assert agent.last_trace_path is not None
    assert agent.last_trace_path.suffix == ".json"
    assert agent.last_trace_path.exists()

    import json
    data = json.loads(agent.last_trace_path.read_text(encoding="utf-8"))
    assert "task" in data
    assert "steps" in data
    assert "final_answer" in data
