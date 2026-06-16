"""Trace persistence for agent runs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .message import RunTrace


class TraceLogger:
    """Save a ReAct trace as JSON or Markdown."""

    def __init__(self, logs_dir: str | Path):
        self.logs_dir = Path(logs_dir)
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def save_json(self, trace: RunTrace, name: str | None = None) -> Path:
        filename = name or f"task_{trace.started_at.replace(':', '').replace('-', '')}.json"
        path = self.logs_dir / filename
        path.write_text(json.dumps(trace.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def save_markdown(self, trace: RunTrace, name: str | None = None) -> Path:
        filename = name or f"task_{trace.started_at.replace(':', '').replace('-', '')}.md"
        path = self.logs_dir / filename
        lines: list[str] = [
            f"# CodeAgent Trace",
            "",
            f"- Task: {trace.task}",
            f"- Started: {trace.started_at}",
            f"- Ended: {trace.ended_at or ''}",
            "",
        ]
        for step in trace.steps:
            lines.extend(
                [
                    f"## Step {step.step}",
                    "",
                    f"Thought: {step.thought}",
                    "",
                    f"Action: {step.action_name or '(none)'}",
                    "",
                    "Arguments:",
                    "",
                    "```json",
                    json.dumps(step.action_arguments, ensure_ascii=False, indent=2),
                    "```",
                    "",
                    "Observation:",
                    "",
                    "```text",
                    step.observation or step.error or "",
                    "```",
                    "",
                ]
            )
            if step.final:
                lines.extend(["Final:", "", step.final, ""])
        lines.extend(["## Final Answer", "", trace.final_answer or ""])
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    def save(self, trace: RunTrace, fmt: str = "json") -> Path:
        if fmt == "md":
            return self.save_markdown(trace)
        return self.save_json(trace)


def compact_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
