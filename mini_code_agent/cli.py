"""Command line interface for Mini Code Agent."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .agent import PlanExecutorAgent, ReActCodeAgent
from .config import Config
from .llm import LLMClient, LLMError
from .logger import TraceLogger
from .tools import (
    BackupFileTool,
    EditFileTool,
    ListBackupsTool,
    ListFilesTool,
    ReadFileTool,
    RestoreFileTool,
    RunPythonTool,
    RunPytestTool,
    SearchTextTool,
    ShowDiffTool,
    ToolRegistry,
    WriteFileTool,
)


def build_registry(workspace: str | Path) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ReadFileTool(workspace))
    registry.register(WriteFileTool(workspace))
    registry.register(EditFileTool(workspace))
    registry.register(ListFilesTool(workspace))
    registry.register(RunPythonTool(workspace))
    registry.register(RunPytestTool(workspace))
    registry.register(SearchTextTool(workspace))
    registry.register(BackupFileTool(workspace))
    registry.register(RestoreFileTool(workspace))
    registry.register(ListBackupsTool(workspace))
    registry.register(ShowDiffTool(workspace))
    return registry


def build_agent(
    workspace: str | Path,
    config: Config | None = None,
    log_format: str = "json",
    agent_type: str = "react",
    max_steps: int | None = None,
) -> ReActCodeAgent | PlanExecutorAgent:
    cfg = config or Config.from_env(workspace)
    registry = build_registry(cfg.workspace)
    logger = TraceLogger(cfg.logs_dir)
    llm = LLMClient(cfg)
    kwargs = {"llm": llm, "registry": registry, "logger": logger, "log_format": log_format}
    if max_steps is not None:
        kwargs["max_steps"] = max_steps
    if agent_type == "plan-executor":
        return PlanExecutorAgent(**kwargs)
    return ReActCodeAgent(**kwargs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mini Code Agent")
    parser.add_argument("task", nargs="*", help="Natural language task. If omitted, enter interactive mode.")
    parser.add_argument("--workspace", "-w", default=".", help="Workspace directory. Default: current directory.")
    parser.add_argument("--max-steps", type=int, default=None, help="Override CODE_AGENT_MAX_STEPS.")
    parser.add_argument("--log-format", choices=["json", "md"], default="json", help="Trace format for interactive runs.")
    parser.add_argument("--agent", choices=["react", "plan-executor"], default="react", help="Agent type to use.")
    args = parser.parse_args(argv)

    config = Config.from_env(args.workspace)
    agent = build_agent(
        config.workspace, config,
        log_format=args.log_format,
        agent_type=args.agent,
        max_steps=args.max_steps,
    )

    print("Mini Code Agent")
    print(f"workspace: {config.workspace}")
    print(f"llm_mode: {config.llm_mode}")
    print(f"agent: {args.agent}")
    print(f"tools: {', '.join(agent.registry.names())}")
    print("commands: :quit, :tools")

    initial_task = " ".join(args.task).strip()
    if initial_task:
        return _run_once(agent, initial_task)

    while True:
        try:
            task = input("\nuser> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            return 0
        if not task:
            continue
        if task in {":q", ":quit", "quit", "exit"}:
            print("bye")
            return 0
        if task == ":tools":
            print(agent.registry.describe())
            continue
        _run_once(agent, task)


def _run_once(agent: ReActCodeAgent | PlanExecutorAgent, task: str) -> int:
    try:
        answer = agent.run(task)
    except LLMError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        return 2
    print("\nassistant>")
    print(answer)
    if agent.last_trace_path:
        print(f"\ntrace: {agent.last_trace_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
