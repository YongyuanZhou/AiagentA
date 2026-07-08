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
每次只能输出一个 JSON 对象，不能输出额外解释文字。

如果需要调用工具，输出：
{
  "thought": "你的思考",
  "action": {
    "name": "工具名",
    "arguments": {"参数名": "参数值"}
  }
}

如果任务完成，输出：
{
  "final": "最终回答，包含做了什么、验证结果、剩余风险"
}

要求：
1. 最多运行限定轮数，不要无限循环。
2. 工具失败时，观察错误并尝试下一步，不要崩溃。
3. 修改代码后优先运行 run_pytest 或 run_python 验证。
4. 不要访问工作区之外的文件。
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

        for step_no in range(1, self.max_steps + 1):
            messages = self._build_messages(task, scratchpad)
            raw = self.llm.chat(messages)
            parsed = self._parse_json(raw)

            if "final" in parsed:
                final = str(parsed["final"])
                trace.steps.append(TraceStep(step=step_no, thought="", final=final))
                trace.finish(final)
                self._remember(task, final)
                self.last_trace = trace
                self.last_trace_path = self.logger.save(trace)
                return final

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
                continue

            result = self.registry.run(name, arguments)
            observation = result.to_observation()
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

    def _build_messages(self, task: str, scratchpad: list[str]) -> list[Message | dict[str, str]]:
        tool_text = self.registry.describe()
        context = "\n".join(scratchpad[-24:])
        return [
            Message("system", SYSTEM_PROMPT),
            Message("system", f"可用工具：\n{tool_text}"),
            Message("user", f"用户任务：{task}\n\n已有执行轨迹：\n{context if context else '(none)'}"),
        ]

    def _parse_json(self, raw: str) -> dict[str, Any]:
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
        if fence:
            text = fence.group(1).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if not match:
                return {
                    "thought": "模型没有返回 JSON，我将把原始输出作为最终回答。",
                    "final": raw,
                }
            data = json.loads(match.group(0))
        if not isinstance(data, dict):
            return {"final": str(data)}
        return data

    def _remember(self, task: str, answer: str) -> None:
        self.history.append(Message("user", task))
        self.history.append(Message("assistant", answer))
        self.history = self.history[-20:]
