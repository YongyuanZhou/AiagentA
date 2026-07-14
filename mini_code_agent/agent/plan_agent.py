"""High-level Plan-Executor-Verifier-Reporter agent.

Implements a structured four-phase pipeline for automated code fixing:
  1. Planner — generates a clear repair plan from the task
  2. Executor — calls tools to execute each plan step
  3. Verifier — runs pytest and judges results
  4. Reporter — outputs a repair summary

When verification fails, the Revisor analyzes the failure and decides whether
to retry the step (with updated guidance) or skip to the next step.

Step numbers are assigned automatically via ``len(trace.steps) + 1`` wherever
a ``TraceStep`` is appended, so the output trace always has gapless monotonic
step numbering.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .base import Agent
from ..llm import LLMClient
from ..logger import TraceLogger
from ..message import Message, RunTrace, TraceStep
from ..tools import ToolRegistry

# ── Phase 1: Planner ───────────────────────────────────────────────────────

PLANNER_SYSTEM_PROMPT = """你是一个代码修复规划器。请根据用户的修复任务，生成一个清晰、可执行的修复计划。

计划应该是一个 JSON 数组，每个元素是一个步骤对象：
{
  "step": 1,
  "description": "具体操作描述",
  "target": "目标文件（没有则留空）",
  "expected": "期望结果"
}

要求：
1. 计划要具体 —— 包含需要读取的文件和需要修改的文件。
2. 在修改代码之前，先规划读取相关文件以理解代码。
3. 每个步骤应可独立验证。
4. 计划不超过 5 个步骤。
"""

# ── Phase 2: Executor ──────────────────────────────────────────────────────

EXECUTOR_SYSTEM_PROMPT = """你是一个代码执行器。请按计划执行当前步骤，每次调用一个工具来完成任务。

每次只能输出一个 JSON 对象，不要输出额外解释文字。

调用工具时输出：
{
  "thought": "你的思考",
  "action": {
    "name": "工具名",
    "arguments": { ... }
  }
}

当前步骤完成时输出（极度重要）：
{
  "thought": "步骤已完成",
  "completed": true,
  "summary": "执行摘要：做了什么，结果是什么"
}

核心规则：
1. 一旦当前步骤的预期目标已达成，立即输出 completed: true，不要多做额外操作。
2. 工具失败时，分析错误原因，修正参数后重试同一个工具。不要换工具回避问题。
3. 修改文件前，先调用 backup_file 备份。
4. 优先使用 edit_file 做精确修改，避免 write_file 重写整个文件。
5. 修改后使用 show_diff 确认变更。
6. 修改完代码后要运行 run_pytest 测试来验证修改是否正确。
7. 不要做多余的事。比如步骤目标是"读取文件"，读完就 completed，不要顺便修改文件。
"""

# ── Phase 2b: Verifier ─────────────────────────────────────────────────────

VERIFIER_SYSTEM_PROMPT = """你是一个测试验证器。请根据当前步骤的目标和 pytest 的结果判断步骤是否成功。

输出 JSON：
{
  "thought": "分析过程",
  "passed": true 或 false,
  "summary": "结果摘要"
}

判断标准：
1. 如果当前步骤只是"读取/分析"代码（不修改代码），只看步骤描述中的目标是否达成，pytest 结果仅供参考。
2. 如果当前步骤涉及修改代码，则只有当所有相关测试用例都通过时 passed 才为 true。
3. 如果 pytest 报告所有测试通过或没有运行 pytest，视为通过。
"""

# ── Phase 2c: Revisor ──────────────────────────────────────────────────────

REVISOR_SYSTEM_PROMPT = """当前步骤执行/验证失败。请分析失败原因并决定下一步。

输出 JSON：
{
  "analysis": "失败原因分析（具体）",
  "suggestion": "具体的修复建议或下一步操作",
  "should_retry": true 或 false
}

判断逻辑：
- should_retry=true：当问题可以重试解决（如工具调用参数错误、路径问题）时
- should_retry=false：当重试也无法解决问题，或需要进入下一个步骤时
"""

# ── Phase 3: Reporter ──────────────────────────────────────────────────────

REPORTER_SYSTEM_PROMPT = """请根据整个修复过程，输出最终的修复总结。

总结应包含：
1. 修复目标概述
2. 每个步骤的执行状态（通过 / 失败）
3. 测试验证结果
4. 剩余风险或注意事项

使用中文输出。
"""


class PlanExecutorAgent(Agent):
    """A structured agent with Planner → Executor+Verifier → Reporter pipeline.

    Each phase is driven by a dedicated LLM prompt. The Executor calls real tools
    in a focused loop per plan step. After execution, the Verifier runs pytest
    and judges the result. If verification fails, the Revisor decides whether to
    retry the same step or skip to the next one.

    Step numbering is derived from ``len(trace.steps) + 1`` wherever a step is
    actually appended, so the output trace is always gapless.
    """

    def __init__(
        self,
        llm: LLMClient,
        registry: ToolRegistry,
        logger: TraceLogger,
        max_steps: int = 40,
        log_format: str = "json",
    ):
        super().__init__("plan_executor")
        self.llm = llm
        self.registry = registry
        self.logger = logger
        self.max_steps = max_steps
        self.log_format = log_format
        self.history: list[Message] = []
        self.last_trace: RunTrace | None = None
        self.last_trace_path = None

    # ── helper ──────────────────────────────────────────────────────────────

    @staticmethod
    def _next_step(trace: RunTrace) -> int:
        """Return the next monotonic step number based on steps already recorded."""
        return len(trace.steps) + 1

    # ═════════════════════════════════════════════════════════════════════
    # Main entry-point
    # ═════════════════════════════════════════════════════════════════════

    def run(self, task: str) -> str:
        """Run the four-phase pipeline and return the final report."""
        trace = RunTrace(task=task)

        # ── Phase 1: Planner ──────────────────────────────────────
        plan = self._plan(task, trace)
        if not plan:
            return "ERROR: 无法生成修复计划。"

        # ── Phase 2: Executor + Verifier loop ────────────────────
        step_results: list[dict[str, Any]] = []
        plan_idx = 0
        previous_error: str | None = None

        while plan_idx < len(plan) and self._next_step(trace) <= self.max_steps:
            plan_step = plan[plan_idx]

            # 2a. Execute current plan step
            exec_result = self._execute_step(
                task, plan_step, trace, previous_error,
            )
            # 2b. Verify the result
            verify_result = self._verify_step(
                task, plan_step, exec_result, trace,
            )

            outcome: dict[str, Any] = {
                "step": plan_step,
                "execution": exec_result,
                "verification": verify_result,
            }
            step_results.append(outcome)

            if verify_result.get("passed", False):
                plan_idx += 1
                previous_error = None
            else:
                # Step failed — ask Revisor what to do
                if self._next_step(trace) > self.max_steps:
                    break
                revision = self._revise_step(
                    task, plan, plan_idx, step_results, trace,
                )
                if revision.get("should_retry", False):
                    previous_error = revision.get("suggestion", "重试当前步骤")
                else:
                    plan_idx += 1
                    previous_error = None

        # ── Phase 3: Reporter ─────────────────────────────────────
        final = self._report(task, plan, step_results, trace)

        trace.finish(final)
        self.last_trace = trace
        self.last_trace_path = self.logger.save(trace, fmt=self.log_format)
        return final

    # ═════════════════════════════════════════════════════════════════════
    # Phase 1 — Planner
    # ═════════════════════════════════════════════════════════════════════

    def _plan(self, task: str, trace: RunTrace) -> list[dict[str, Any]]:
        """Ask the LLM to produce a structured repair plan."""
        messages = [
            Message("system", PLANNER_SYSTEM_PROMPT),
            Message("user", f"任务：{task}"),
        ]
        raw = self.llm.chat(messages)
        plan = self._parse_json_array(raw)

        observation = (
            json.dumps(plan, ensure_ascii=False, indent=2)
            if plan
            else f"JSON 解析失败，原始输出：{raw[:300]}"
        )
        trace.steps.append(
            TraceStep(
                step=self._next_step(trace),
                thought="Planner: 生成修复计划",
                action_name="__planner__",
                action_arguments={"task": task},
                observation=observation,
            )
        )
        return plan if plan else []

    # ═════════════════════════════════════════════════════════════════════
    # Phase 2a — Executor
    # ═════════════════════════════════════════════════════════════════════

    def _execute_step(
        self,
        task: str,
        plan_step: dict[str, Any],
        trace: RunTrace,
        previous_error: str | None = None,
    ) -> dict[str, Any]:
        """Execute one plan step using a focused ReAct-style tool loop.

        Loops until either:
        - The LLM outputs ``{"completed": true, "summary": "..."}``
        - The outer ``max_steps`` is exhausted (checked at each iteration)

        Returns exec_result_dict.
        """
        step_desc = plan_step.get("description", "")
        step_target = plan_step.get("target", "")

        scratchpad: list[str] = []
        exec_context = f"当前步骤：{step_desc}"
        if step_target:
            exec_context += f"\n目标文件：{step_target}"
        if previous_error:
            exec_context += f"\n\n之前的尝试失败：\n{previous_error}"

        tool_call_idx = 0
        consecutive_failures = 0

        while self._next_step(trace) <= self.max_steps:
            tool_call_idx += 1
            step_no = self._next_step(trace)

            scratch_context = "\n".join(scratchpad[-20:]) if scratchpad else "(无)"
            tool_text = self.registry.describe()

            # ── Inject hard-stop guard if the LLM repeats the same mistake ──
            guard_message = None
            if consecutive_failures >= 2:
                guard_message = (
                    "WARNING: 工具调用连续失败多次。"
                    "请仔细阅读错误信息，**修正参数**后重试。"
                    f"如果无法修复，直接输出 completed: true 标记步骤完成并说明原因。"
                )

            messages = [
                Message("system", EXECUTOR_SYSTEM_PROMPT),
                Message("system", f"可用工具：\n{tool_text}"),
            ]
            if guard_message:
                messages.append(Message("system", guard_message))
            messages.append(
                Message(
                    "user",
                    f"任务：{task}\n\n{exec_context}\n\n"
                    f"已有执行记录：\n{scratch_context}",
                ),
            )
            raw = self.llm.chat(messages)
            parsed = self._parse_json(raw)

            # ── Parse error → give feedback & retry ────────────
            if "__parse_error__" in parsed:
                obs = (
                    f"ERROR: 输出不是合法 JSON。请只输出一个 JSON 对象。\n"
                    f"原始输出：{raw[:400]}"
                )
                scratchpad.append(f"Observation: {obs}")
                trace.steps.append(
                    TraceStep(step=step_no, thought="", error=obs)
                )
                continue

            # ── Step completed ─────────────────────────────────
            if parsed.get("completed"):
                summary = parsed.get("summary", "步骤执行完成")
                trace.steps.append(
                    TraceStep(
                        step=step_no,
                        thought=parsed.get("thought", ""),
                        action_name="__complete__",
                        action_arguments={"summary": summary},
                        observation=summary,
                    )
                )
                return {
                    "completed": True,
                    "summary": summary,
                    "tool_calls_used": tool_call_idx,
                }

            # ── Tool call ──────────────────────────────────────
            thought = str(parsed.get("thought", ""))
            action = parsed.get("action") or {}
            name = str(action.get("name", ""))
            arguments = action.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {"input": str(arguments)}

            if not name:
                obs = (
                    "WARNING: 你输出了一个 JSON 但没有 action 也没有 completed。"
                    "如果需要完成当前步骤请输出 completed: true；"
                    "如果需要继续执行请输出 action。"
                )
                trace.steps.append(
                    TraceStep(step=step_no, thought=thought, error=obs)
                )
                scratchpad.append(f"Observation: {obs}")
                continue

            result = self.registry.run(name, arguments)
            if not result.ok:
                tool_obj = self.registry.get(name)
                schema_hint = ""
                if tool_obj and tool_obj.args_schema:
                    schema_hint = (
                        f"\n期望参数：{json.dumps(tool_obj.args_schema, ensure_ascii=False)}"
                    )
                obs = f"工具 {name} 调用失败：{result.output}{schema_hint}"

                # ── Track any consecutive failure (same or different tool) ─
                consecutive_failures += 1
            else:
                obs = result.to_observation()
                consecutive_failures = 0

            trace.steps.append(
                TraceStep(
                    step=step_no,
                    thought=thought,
                    action_name=name,
                    action_arguments=arguments,
                    observation=obs,
                )
            )
            scratchpad.append(f"Thought: {thought}")
            scratchpad.append(
                f"Action: {json.dumps(action, ensure_ascii=False)}"
            )
            scratchpad.append(f"Observation: {obs}")

        # ── Outer max_steps exhausted ──────────────────────
        exhausted_msg = f"步骤未完成（总步数 {self.max_steps} 已耗尽）。"
        trace.steps.append(
            TraceStep(
                step=self._next_step(trace),
                thought="Executor: 步数耗尽",
                error=exhausted_msg,
            )
        )
        return {
            "completed": False,
            "summary": exhausted_msg,
        }

    # ═════════════════════════════════════════════════════════════════════
    # Phase 2b — Verifier
    # ═════════════════════════════════════════════════════════════════════

    def _verify_step(
        self,
        task: str,
        plan_step: dict[str, Any],
        exec_result: dict[str, Any],
        trace: RunTrace,
    ) -> dict[str, Any]:
        """Verify the step result — run pytest only for modification steps.

        Returns verify_result_dict.
        """
        # If the step didn't complete, skip verification
        if not exec_result.get("completed"):
            return {
                "passed": False,
                "summary": "步骤未完成，跳过验证",
            }

        step_desc = (plan_step.get("description", "") or "").lower()
        is_read_only = any(
            kw in step_desc
            for kw in ["读取", "阅读", "理解", "了解", "分析", "列出", "搜索"]
        )

        # Read-only / analysis steps automatically pass verification
        if is_read_only:
            return {
                "passed": True,
                "summary": "分析/读取步骤，无需测试验证",
            }

        # No target file — treat as non-modification
        target = plan_step.get("target", "")
        if not target:
            return {
                "passed": True,
                "summary": "非修改步骤，无需验证",
            }

        # ── Modification step: run pytest ─────────────────────
        step_no = self._next_step(trace)
        pytest_result = self.registry.run("run_pytest", {})

        trace.steps.append(
            TraceStep(
                step=step_no,
                thought="Verifier: 运行 pytest",
                action_name="run_pytest",
                action_arguments={},
                observation=pytest_result.to_observation(),
            )
        )

        # ── LLM judges the result ──────────────────────────────
        step_no = self._next_step(trace)
        messages = [
            Message("system", VERIFIER_SYSTEM_PROMPT),
            Message(
                "user",
                f"任务：{task}\n"
                f"当前步骤：{plan_step.get('description', '')}\n\n"
                f"pytest 执行结果：\n{pytest_result.output}\n\n"
                f"请判断测试是否通过。",
            ),
        ]
        raw = self.llm.chat(messages)
        parsed = self._parse_json(raw)

        if "__parse_error__" in parsed:
            passed = pytest_result.ok
            summary = f"验证输出解析失败，以 pytest 退出码为准：{pytest_result.output[:200]}"
        else:
            passed = parsed.get("passed", False)
            summary = parsed.get("summary", pytest_result.output[:200])

        trace.steps.append(
            TraceStep(
                step=step_no,
                thought=parsed.get("thought", "") if "__parse_error__" not in parsed else "",
                action_name="__verifier__",
                action_arguments={},
                observation=f"passed={passed} | {summary}",
            )
        )

        return {
            "passed": passed,
            "summary": summary,
            "pytest_output": pytest_result.output,
        }

    # ═════════════════════════════════════════════════════════════════════
    # Phase 2c — Revisor
    # ═════════════════════════════════════════════════════════════════════

    def _revise_step(
        self,
        task: str,
        plan: list[dict[str, Any]],
        failed_idx: int,
        step_results: list[dict[str, Any]],
        trace: RunTrace,
    ) -> dict[str, Any]:
        """Analyze a failed verification and decide whether to retry or skip.

        Returns revision_dict.
        """
        # Build detailed context from actual execution trace steps
        relevant_steps = trace.steps[-min(len(trace.steps), 10):]
        trace_detail_lines: list[str] = []
        for ts in relevant_steps:
            if ts.action_name and ts.action_name.startswith("__"):
                continue  # skip internal steps
            trace_detail_lines.append(
                f"[Step {ts.step}] {ts.action_name or '(思考)'}"
            )
            if ts.observation:
                trace_detail_lines.append(f"  → {ts.observation[:200]}")
        trace_detail = "\n".join(trace_detail_lines[-20:])

        # Also build a compact summary of verification results
        context_lines: list[str] = []
        for sr in step_results:
            s = sr["step"]
            v = sr["verification"]
            status = "通过" if v.get("passed") else "失败"
            context_lines.append(
                f"步骤 {s.get('step', '?')}: {s.get('description', '')}"
                f" → {status} | {v.get('summary', '')[:120]}"
            )

        remaining = plan[failed_idx:]  # remaining plan steps

        messages = [
            Message("system", REVISOR_SYSTEM_PROMPT),
            Message(
                "user",
                f"任务：{task}\n\n"
                f"执行情况：\n" + "\n".join(context_lines) + "\n\n"
                f"最近的工具调用详情：\n{trace_detail}\n\n"
                f"剩余计划步骤：\n"
                f"{json.dumps(remaining, ensure_ascii=False, indent=2)}\n\n"
                f"请分析失败原因并决定如何继续。",
            ),
        ]
        raw = self.llm.chat(messages)
        parsed = self._parse_json(raw)

        step_no = self._next_step(trace)
        if "__parse_error__" in parsed:
            fallback: dict[str, Any] = {
                "analysis": "解析失败",
                "suggestion": raw[:300],
                "should_retry": False,
            }
            trace.steps.append(
                TraceStep(
                    step=step_no,
                    thought="Revisor: 解析失败",
                    error=raw[:300],
                )
            )
            return fallback

        trace.steps.append(
            TraceStep(
                step=step_no,
                thought=parsed.get("analysis", ""),
                action_name="__revisor__",
                action_arguments={"remaining_plan": remaining},
                observation=parsed.get("suggestion", ""),
            )
        )

        return {
            "analysis": parsed.get("analysis", ""),
            "suggestion": parsed.get("suggestion", ""),
            "should_retry": parsed.get("should_retry", False),
        }

    # ═════════════════════════════════════════════════════════════════════
    # Phase 3 — Reporter
    # ═════════════════════════════════════════════════════════════════════

    def _report(
        self,
        task: str,
        plan: list[dict[str, Any]],
        step_results: list[dict[str, Any]],
        trace: RunTrace,
    ) -> str:
        """Generate the final repair summary."""
        context_lines: list[str] = []
        for sr in step_results:
            s = sr["step"]
            v = sr["verification"]
            status = "✅ 通过" if v.get("passed") else "❌ 失败"
            context_lines.append(
                f"步骤 {s.get('step', '?')}: {s.get('description', '')}\n"
                f"  状态: {status}\n"
                f"  详情: {v.get('summary', '')}"
            )

        step_no = self._next_step(trace)
        messages = [
            Message("system", REPORTER_SYSTEM_PROMPT),
            Message(
                "user",
                f"任务：{task}\n\n"
                f"原始计划：\n"
                f"{json.dumps(plan, ensure_ascii=False, indent=2)}\n\n"
                f"执行结果：\n" + "\n".join(context_lines) + "\n\n"
                f"请输出修复总结。",
            ),
        ]
        final = self.llm.chat(messages)

        trace.steps.append(
            TraceStep(
                step=step_no,
                thought="Reporter: 生成修复总结",
                action_name="__report__",
                action_arguments={},
                observation=final[:600],
            )
        )
        return final

    # ═════════════════════════════════════════════════════════════════════
    # Parsing helpers
    # ═════════════════════════════════════════════════════════════════════

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        """Parse a JSON object from LLM output.

        Handles code fences (```json … ```) and bare JSON objects.
        Returns a dict, or {"__parse_error__": True} on failure.
        """
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
        if fence:
            text = fence.group(1).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if not match:
                return {"__parse_error__": True, "raw": raw}
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError:
                return {"__parse_error__": True, "raw": raw}
        if not isinstance(data, dict):
            return {"final": str(data)}
        return data

    @staticmethod
    def _parse_json_array(raw: str) -> list[dict[str, Any]] | None:
        """Parse a JSON array from LLM output.

        Handles code fences and bare JSON arrays.
        Returns a list of dicts, or None on failure.
        """
        text = raw.strip()
        fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
        if fence:
            text = fence.group(1).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\[.*\]", text, flags=re.DOTALL)
            if not match:
                return None
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
        if isinstance(data, list):
            return data
        return None
# ── Keep the original PlanAndSolveAgent available ──────────────────────────

class PlanAndSolveAgent(Agent):
    """Ask the LLM for a plan, then ask it to solve using that plan.

    This is the original teaching scaffold, kept for reference.
    """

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
