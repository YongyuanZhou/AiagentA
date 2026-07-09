"""JSON-based ReAct Code Agent."""

from __future__ import annotations

import json
import re
from typing import Any

from .base import Agent
from ..llm import LLMClient
from ..logger import TraceLogger
from ..message import Message, RunTrace, TraceStep
from ..tools import ToolRegistry


SYSTEM_PROMPT = """你是一个用于 Python 项目开发的最小 Code Agent。

你需要遵循 ReAct 循环：Thought -> Action -> Observation -> Final。
每次只能输出一个 JSON 对象，不能输出额外解释文字。JSON 必须严格合法（双引号、逗号、括号完整）。

--- 正确的输出格式 ---

调用工具时（严格执行任务，不要提前结束）：
{"thought": "我现在的思考……", "action": {"name": "工具名", "arguments": {"参数名": "参数值"}}}

任务完成时（必须确认验证通过或无法继续）：
{"final": "最终回答，包含做了什么、验证结果、剩余风险"}

--- 禁止的行为 ---

1. 不要在 JSON 前后添加任何语气词、解释文字或 markdown。
2. 不要输出多个 JSON 对象，每次只输出一个。
3. 不要使用不存在的工具名，先用 list_files 等观察工具确认环境。

--- 要求 ---

1. 最多运行限定轮数，不要无限循环。
2. 工具失败时，观察错误并尝试下一步，不要崩溃。
3. 修改代码后优先运行 run_pytest 或 run_python 验证。
4. 不要访问工作区之外的文件。
5. 文件名和路径必须带后缀（如 test.py），不要省略。
"""


class ReActCodeAgent(Agent):
    """A small ReAct agent that dispatches JSON actions to registered tools."""

    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        logger: TraceLogger,
        max_steps: int = 10,
    ):
        super().__init__("react_code_agent")
        self.llm = llm
        self.registry = registry
        self.logger = logger
        self.max_steps = max_steps
        self.history: list[Message] = []
        self.last_trace: RunTrace | None = None
        self.last_trace_path = None

    def run(self, task: str) -> str:
        trace = RunTrace(task=task)
        scratchpad: list[str] = []
        consecutive_failures = 0

        for step_no in range(1, self.max_steps + 1):
            # --- JSON 解析失败重试循环（最多重试 2 次） ---
            parsed = None
            parse_retries = 0
            while parse_retries <= 2:
                messages = self._build_messages(task, scratchpad)
                raw = self.llm.chat(messages)
                parsed = self._parse_json(raw)

                # 检查解析是否成功
                if parsed is not None and "final" in parsed:
                    final = str(parsed["final"])
                    trace.steps.append(TraceStep(step=step_no, thought="", final=final))
                    trace.finish(final)
                    self._remember(task, final)
                    self.last_trace = trace
                    self.last_trace_path = self.logger.save(trace)
                    return final

                if parsed is not None and "action" in parsed:
                    break  # 解析成功，进入执行

                # 解析失败，重试
                parse_retries += 1
                if parse_retries > 2:
                    final = f"JSON 解析连续失败 {parse_retries} 次，终止任务。最后输出：{raw[:200]}"
                    trace.steps.append(
                        TraceStep(step=step_no, thought="", error=final)
                    )
                    trace.finish(final)
                    self.last_trace = trace
                    self.last_trace_path = self.logger.save(trace)
                    return final

                scratchpad.append(
                    f"Thought: 模型输出格式不正确，需要重新生成合法 JSON。"
                )
                scratchpad.append(
                    f"Observation: ERROR: JSON 解析失败，输出不合法。"
                    f"请严格只输出一个 JSON 对象，不要添加额外文字。"
                )

            thought = str(parsed.get("thought", ""))
            action = parsed.get("action") or {}
            name = str(action.get("name", ""))
            arguments = action.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {"input": arguments}

            if not name:
                observation = "ERROR: missing action.name"
                trace.steps.append(
                    TraceStep(step=step_no, thought=thought, error=observation)
                )
                scratchpad.append(f"Thought: {thought}")
                scratchpad.append(f"Observation: {observation}")
                consecutive_failures += 1
                continue

            result = self.registry.run(name, arguments)
            observation = result.to_observation()

            # --- 工具失败自动恢复：添加恢复引导 ---
            if not result.ok:
                consecutive_failures += 1
                recovery_hint = self._build_recovery_hint(
                    name, arguments, result.output, consecutive_failures
                )
                observation += "\n" + recovery_hint
            else:
                consecutive_failures = 0

            trace.steps.append(
                TraceStep(
                    step=step_no,
                    thought=thought,
                    action_name=name,
                    action_arguments=arguments,
                    observation=observation,
                )
            )
            scratchpad.append(f"Thought: {thought}")
            scratchpad.append(f"Action: {json.dumps(action, ensure_ascii=False)}")
            scratchpad.append(f"Observation: {observation}")

        final = f"达到最大轮数 {self.max_steps}，任务尚未明确完成。请查看运行轨迹继续调试。"
        trace.finish(final)
        self._remember(task, final)
        self.last_trace = trace
        self.last_trace_path = self.logger.save(trace)
        return final

    def _build_messages(self, task: str, scratchpad: list[str]) -> list[Message]:
        tool_text = self.registry.describe()
        context = self._compress_scratchpad(scratchpad)
        return [
            Message("system", SYSTEM_PROMPT),
            Message("system", f"可用工具：\n{tool_text}"),
            Message("user", f"用户任务：{task}\n\n已有执行轨迹：\n{context if context else '(none)'}"),
        ]

    def _compress_scratchpad(self, scratchpad: list[str]) -> str:
        """智能裁剪执行轨迹：保留近期完整步骤，早期步骤压缩为摘要。"""
        if not scratchpad:
            return "(none)"

        # 按 step 分组（每个 step 包含 Thought / Action / Observation）
        steps: list[list[str]] = []
        current: list[str] = []
        for line in scratchpad:
            if line.startswith("Thought:") and current:
                steps.append(current)
                current = []
            current.append(line)
        if current:
            steps.append(current)

        # 保留最近 4 个完整步骤，其余压缩为摘要
        keep_recent = 4
        if len(steps) <= keep_recent + 1:
            return "\n".join(scratchpad)

        early_steps = steps[:-keep_recent]
        recent_steps = steps[-keep_recent:]

        # 摘要：只保留每一步的关键信息
        summary_lines: list[str] = []
        summary_lines.append(f"[前 {len(early_steps)} 步摘要]")
        for i, step_lines in enumerate(early_steps, 1):
            # 提取 thought 和是否有错误/观察结论
            thought = ""
            observation = ""
            for line in step_lines:
                if line.startswith("Thought:"):
                    thought = line[len("Thought:"):].strip()[:60]
                elif line.startswith("Observation:"):
                    obs = line[len("Observation:"):].strip()
                    # 只保留错误信息或简短摘要
                    if "ERROR:" in obs or "Error" in obs:
                        observation = f" ⚠️ {obs[:80]}"
                    else:
                        observation = " ✅ done"
            # 保留含错误的步骤完整
            if "⚠️" in observation:
                summary_lines.append(f"  步骤{i}: {thought} → {observation}")
            else:
                summary_lines.append(f"  步骤{i}: {thought}")

        # 分隔线 + 最近步骤完整展示
        summary_lines.append("")
        summary_lines.append(f"[最近 {keep_recent} 步详细轨迹]")
        for step_lines in recent_steps:
            summary_lines.extend(step_lines)

        return "\n".join(summary_lines)

    def _parse_json(self, raw: str) -> dict[str, Any] | None:
        """解析 LLM 输出的 JSON 字符串。

        返回 dict 表示解析成功，返回 None 表示完全无法解析（触发重试）。
        """
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
        if fence:
            text = fence.group(1).strip()
        # 尝试直接解析
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # 尝试从文本中提取 {...}
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if not match:
                return None  # 完全无 JSON，触发重试
            try:
                data = json.loads(match.group(0))
            except (json.JSONDecodeError, ValueError):
                return None  # 提取内容仍非法，触发重试
        if not isinstance(data, dict):
            return None
        return data

    def _build_recovery_hint(
        self, tool_name: str, arguments: dict, error_msg: str, fail_count: int
    ) -> str:
        """根据工具名称和错误类型生成恢复引导，帮助 LLM 调整策略。"""
        err_lower = error_msg.lower()

        # --- 文件/路径类错误 ---
        if "filenotfounderror" in err_lower or "no such file" in err_lower:
            path = arguments.get("path", arguments.get("file", "?"))
            return (
                f"\n[恢复提示] 文件不存在：{path}。请先使用 list_files 列出实际存在的文件，"
                f"确认正确路径后再重试（可能是文件名写错、路径不对）。"
            )

        # --- 命令执行类错误 ---
        if "returned non-zero exit" in err_lower or "command not found" in err_lower:
            return (
                f"\n[恢复提示] 命令执行失败。请检查：命令名是否正确、是否需要安装依赖。"
                f"若确认无法执行，请考虑用其他方式（如 run_python 替代命令行）完成目标。"
            )

        # --- 模块导入 / 语法错误 ---
        if ("modulenotfounderror" in err_lower or "importerror" in err_lower
                or "syntaxerror" in err_lower):
            return (
                f"\n[恢复提示] Python 代码有问题。检查：模块名是否正确、pip 包有没装、"
                f"代码有没语法错误。先 read_file 查看源码确认问题。"
            )

        # --- 参数类型错误 ---
        if "typeerror" in err_lower or "valueerror" in err_lower:
            return (
                f"\n[恢复提示] 参数值有误。检查工具 {tool_name} 的参数名和值是否正确，"
                f"需要什么类型、值范围是什么。"
            )

        # --- 连续失败 ---
        if fail_count >= 3:
            return (
                f"\n[恢复提示] 工具连续 {fail_count} 次失败，请暂停当前失败的操作，"
                f"切换思路：先通过 list_files、read_file 等观察性工具了解情况后，再制定新的方案。"
            )

        # --- 通用兜底 ---
        return (
            f"\n[恢复提示] 工具 {tool_name} 执行失败。建议：检查参数是否正确、"
            f"前置条件是否满足，或换一个思路/工具来达到目标。"
        )

    def _remember(self, task: str, answer: str) -> None:
        self.history.append(Message("user", task))
        self.history.append(Message("assistant", answer))
        self.history = self.history[-20:]
