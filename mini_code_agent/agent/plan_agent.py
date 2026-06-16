"""Minimal Plan-and-Solve agent.

This module is intentionally small: it gives students a readable comparison
point against ReAct. It does not execute tools by itself.
"""

from __future__ import annotations

from .base import Agent
from ..llm import LLMClient
from ..message import Message


class PlanAndSolveAgent(Agent):
    """Ask the LLM for a plan, then ask it to solve using that plan."""

    def __init__(self, llm: LLMClient):
        super().__init__("plan_and_solve")
        self.llm = llm

    def run(self, task: str) -> str:
        plan = self.llm.chat(
            [
                Message("system", "请把用户任务拆成简短、可执行的步骤。"),
                Message("user", task),
            ]
        )
        return self.llm.chat(
            [
                Message("system", "请根据计划完成任务，并说明结果。"),
                Message("user", f"任务：{task}\n\n计划：\n{plan}"),
            ]
        )
