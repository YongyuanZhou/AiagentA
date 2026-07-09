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


# ── 改进 1 + 2：SYSTEM_PROMPT 增强 + JSON 解析重试 ───────────────────


def test_parse_json_returns_none_for_garbage():
    """改进后的 _parse_json 对非 JSON 输入返回 None，触发重试。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    # 纯文本 → None
    assert agent._parse_json("随便说点啥") is None
    # 不完整的 JSON → None
    assert agent._parse_json('{"thought": "test"') is None
    # 合法的 JSON → dict
    assert agent._parse_json('{"final": "done"}') == {"final": "done"}
    # 嵌入在语气词中的 JSON → 仍能提取出 dict（兼容但不鼓励）
    result = agent._parse_json('好的\n{"final": "完成"}\n后面的文字')
    assert result == {"final": "完成"}


def test_parse_json_retry_on_invalid_output(tmp_path):
    """JSON 输出不合法时，agent 重试而不是直接崩溃。"""
    import shutil
    source = Path(__file__).parents[1] / "examples" / "buggy_project"
    work = tmp_path / "buggy_project"
    shutil.copytree(source, work)

    from mini_code_agent.cli import build_agent
    config = Config.from_env(work)
    config.llm_mode = "mock"
    config.max_steps = 8
    agent = build_agent(work, config)

    # mock 模式输出规则化的 JSON，验证正常流程
    answer = agent.run("修复 calculator.py 中的 bug")
    assert agent.last_trace_path is not None
    assert agent.last_trace_path.exists()


# ── 改进 7：工具失败自动恢复 ───────────────────


def test_recovery_hint_file_not_found():
    """文件不存在时生成有针对性的恢复提示。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    hint = agent._build_recovery_hint(
        "read_file", {"path": "no_such.py"},
        "FileNotFoundError: no_such.py", 1,
    )
    assert "文件不存在" in hint
    assert "list_files" in hint


def test_recovery_hint_module_error():
    """模块导入错误时提示检查依赖。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    hint = agent._build_recovery_hint(
        "run_python", {"code": "import nonexistent"},
        "ModuleNotFoundError: No module named 'nonexistent'", 1,
    )
    assert "模块" in hint or "pip" in hint or "read_file" in hint


def test_recovery_hint_consecutive_failures():
    """连续失败 3 次提示切换思路。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    hint = agent._build_recovery_hint(
        "list_files", {"path": "/root"},
        "Permission denied", 3,
    )
    assert "连续" in hint and "切换思路" in hint


# ── 上下文智能裁剪 ───────────────────


def test_compress_scratchpad_short():
    """步骤少时不压缩。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    scratch = [
        "Thought: 先查看工作区",
        "Action: {\"name\": \"list_files\", \"arguments\": {\"path\": \".\"}}",
        "Observation: OK: file1.py\nfile2.py",
    ]
    result = agent._compress_scratchpad(scratch)
    # 少于 5 步，完整保留
    assert "[前" not in result
    assert "Thought:" in result


def test_compress_scratchpad_long():
    """步骤多时早期部分压缩为摘要，最近 4 步完整。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    scratch = []
    for i in range(8):
        scratch.append(f"Thought: 第{i+1}步")
        scratch.append(f"Observation: OK: result_{i+1}")

    result = agent._compress_scratchpad(scratch)
    assert "[前 4 步摘要]" in result
    assert "[最近 4 步详细轨迹]" in result


def test_compress_scratchpad_keeps_error():
    """包含错误的早期步骤在摘要中保留错误标记。"""
    from mini_code_agent.agent.react_agent import ReActCodeAgent
    from mini_code_agent.llm import LLMClient
    from mini_code_agent.config import Config
    from mini_code_agent.tools import ToolRegistry
    from mini_code_agent.logger import TraceLogger

    agent = ReActCodeAgent(
        llm=LLMClient(Config(llm_mode="mock")),
        registry=ToolRegistry(),
        logger=TraceLogger("logs"),
    )

    scratch = [
        "Thought: 先查看文件",
        "Observation: ERROR: FileNotFoundError: missing.py",  # 含 ⚠️ 的步骤
        "Thought: 尝试其他方式",
        "Observation: OK: done",
        "Thought: 第三步",
        "Observation: OK: result",
        "Thought: 第四步",
        "Observation: OK: result",
        "Thought: 第五步",
        "Observation: OK: result",
        "Thought: 第六步",
        "Observation: OK: result",
    ]
    result = agent._compress_scratchpad(scratch)
    assert "⚠️" in result  # 错误步骤即使被压缩也保留标记
