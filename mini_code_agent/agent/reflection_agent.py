"""Minimal Reflection agent.

This class is a teaching scaffold: students can expand it into a real evaluator
or self-correction loop.
"""

from __future__ import annotations

from .base import Agent
from ..llm import LLMClient
from ..message import Message


class ReflectionAgent(Agent):
    """Generate an answer, critique it, then revise once."""

    def __init__(self, llm: LLMClient):
        super().__init__("reflection")
        self.llm = llm

    def run(self, task: str) -> str:
        draft = self.llm.chat([Message("system", "请先给出一个初稿。"), Message("user", task)])
        critique = self.llm.chat(
            [
                Message("system", "请检查初稿是否遗漏需求、是否有明显错误。"),
                Message("user", f"任务：{task}\n\n初稿：\n{draft}"),
            ]
        )
        return self.llm.chat(
            [
                Message("system", "请根据检查意见输出最终答案。"),
                Message("user", f"任务：{task}\n\n初稿：\n{draft}\n\n检查意见：\n{critique}"),
            ]
        )
