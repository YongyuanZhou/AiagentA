"""Unified LLM client with real and mock modes."""

from __future__ import annotations

import json
import re
from typing import Iterable

from .config import Config
from .message import Message


class LLMError(RuntimeError):
    """Raised when a model call fails."""


class LLMClient:
    """A tiny OpenAI-compatible LLM wrapper.

    Modes:
    - real: call an OpenAI-compatible chat completions API.
    - mock: return rule-based JSON actions for local development and tests.
    """

    def __init__(self, config: Config):
        self.config = config
        self.mode = config.llm_mode

    def chat(self, messages: list[Message | dict[str, str]]) -> str:
        normalized = [m.to_dict() if isinstance(m, Message) else m for m in messages]
        if self.mode == "mock":
            return self._mock_chat(normalized)
        if self.mode == "real":
            return self._real_chat(normalized)
        raise LLMError(f"unsupported LLM_MODE: {self.mode}")

    def _real_chat(self, messages: list[dict[str, str]]) -> str:
        try:
            from openai import OpenAI  # type: ignore
        except Exception as exc:
            raise LLMError("real mode requires `pip install openai`") from exc

        try:
            client = OpenAI(
                api_key=self.config.llm_api_key,
                base_url=self.config.llm_base_url,
                timeout=self.config.llm_timeout,
            )
            response = client.chat.completions.create(
                model=self.config.llm_model,
                messages=messages,
                temperature=0.2,
            )
            content = response.choices[0].message.content
            if not content:
                raise LLMError("model returned empty content")
            return content
        except Exception as exc:
            raise LLMError(f"LLM call failed: {exc}") from exc

    def _mock_chat(self, messages: list[dict[str, str]]) -> str:
        text = "\n".join(m.get("content", "") for m in messages[-4:])
        observations = self._extract_observations(text)
        action_history = self._extract_actions(text)
        task = self._extract_task(text)
        lower_task = task.lower()

        is_bugfix_task = any(word in lower_task for word in ["bug", "fix", "修复", "pytest", "calculator.py"])
        is_structure_task = any(word in lower_task for word in ["list", "structure", "结构", "目录", "查看项目"])

        if is_structure_task and "list_files" in action_history:
            return json.dumps(
                {"final": f"项目结构已读取：\n{observations or '(empty)'}"},
                ensure_ascii=False,
            )

        if is_bugfix_task and "run_pytest" in action_history:
            obs_lower = observations.lower()
            if "no module named pytest" in obs_lower:
                return json.dumps(
                    {"final": "已修改源码；当前环境未安装 pytest，因此无法完成测试验证。请先安装依赖：pip install -r requirements.txt，然后重新运行 run_pytest。"},
                    ensure_ascii=False,
                )
            if "passed" in obs_lower:
                return json.dumps(
                    {"final": "已完成示例修复并通过 pytest。请查看 logs/ 中保存的运行轨迹。"},
                    ensure_ascii=False,
                )
            return json.dumps(
                {"final": "已尝试修复并运行 pytest，但测试仍未通过。请查看运行轨迹中的 pytest 输出继续调试。"},
                ensure_ascii=False,
            )

        if is_bugfix_task and "write_file" in action_history:
            return json.dumps(
                {
                    "thought": "源码已修改，需要运行 pytest 验证。",
                    "action": {"name": "run_pytest", "arguments": {"path": "."}},
                },
                ensure_ascii=False,
            )

        if is_bugfix_task and "def divide" in observations:
            fixed = (
                "def add(a, b):\n"
                "    return a + b\n\n\n"
                "def divide(a, b):\n"
                "    if b == 0:\n"
                "        raise ValueError(\"division by zero\")\n"
                "    return a / b\n\n\n"
                "def average(numbers):\n"
                "    if not numbers:\n"
                "        raise ValueError(\"numbers must not be empty\")\n"
                "    return sum(numbers) / len(numbers)\n"
            )
            return json.dumps(
                {
                    "thought": "源码缺少除零和空列表处理，我将写入一个可通过基础测试的版本。",
                    "action": {"name": "write_file", "arguments": {"path": "calculator.py", "content": fixed}},
                },
                ensure_ascii=False,
            )

        if is_bugfix_task:
            return json.dumps(
                {
                    "thought": "这是 Python 自动修复任务，我先查看 calculator.py。",
                    "action": {"name": "read_file", "arguments": {"path": "calculator.py"}},
                },
                ensure_ascii=False,
            )

        if "pytest" in observations.lower() and ("failed" in observations.lower() or "error" in observations.lower()):
            return json.dumps(
                {
                    "thought": "pytest 失败了，我需要查看测试和源代码定位问题。",
                    "action": {"name": "search_text", "arguments": {"path": ".", "keyword": "def "}},
                },
                ensure_ascii=False,
            )
        if is_structure_task:
            return json.dumps(
                {
                    "thought": "用户想了解项目结构，我先列出工作区文件。",
                    "action": {"name": "list_files", "arguments": {"path": "."}},
                },
                ensure_ascii=False,
            )
        if observations:
            return json.dumps(
                {"final": "我已经完成本轮观察。mock 模式只提供规则示例，接下来可切换 real 模式使用真实模型。"},
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "thought": "我先查看当前工作区，建立基础上下文。",
                "action": {"name": "list_files", "arguments": {"path": "."}},
            },
            ensure_ascii=False,
        )

    def _extract_observations(self, text: str) -> str:
        pieces: list[str] = []
        current: list[str] = []
        in_observation = False
        for line in text.splitlines():
            if line.startswith("Observation:"):
                if current:
                    pieces.append("\n".join(current).strip())
                    current = []
                in_observation = True
                current.append(line[len("Observation:") :].strip())
                continue
            if in_observation and (line.startswith("Thought:") or line.startswith("Action:")):
                pieces.append("\n".join(current).strip())
                current = []
                in_observation = False
            elif in_observation:
                current.append(line)
        if current:
            pieces.append("\n".join(current).strip())
        return "\n".join(pieces)

    def _extract_actions(self, text: str) -> list[str]:
        names: list[str] = []
        for match in re.finditer(r'"name"\s*:\s*"([^"]+)"', text):
            names.append(match.group(1))
        return names

    def _extract_task(self, text: str) -> str:
        match = re.search(r"用户任务：(.*?)\n\n已有执行轨迹：", text, flags=re.DOTALL)
        if match:
            return match.group(1).strip()
        return text

    def stream(self, messages: list[Message | dict[str, str]]) -> Iterable[str]:
        yield self.chat(messages)
