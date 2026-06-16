"""Configuration helpers.

The assignment requires that model settings come from environment variables and
that API keys are never hard-coded. This module keeps that rule in one place.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


@dataclass
class Config:
    """Runtime configuration for Mini Code Agent."""

    llm_mode: str = "mock"
    llm_base_url: str = "http://localhost:4000/v1"
    llm_api_key: str = "dummy-key"
    llm_model: str = "mock-code-model"
    llm_timeout: int = 60
    max_steps: int = 10
    workspace: Path = Path(".")
    logs_dir: Path = Path("logs")

    @classmethod
    def from_env(cls, workspace: str | Path = ".") -> "Config":
        workspace_path = Path(workspace).resolve()
        logs_dir = Path(os.getenv("CODE_AGENT_LOG_DIR", "logs"))
        if not logs_dir.is_absolute():
            logs_dir = workspace_path / logs_dir

        return cls(
            llm_mode=os.getenv("LLM_MODE", "mock").strip().lower(),
            llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:4000/v1"),
            llm_api_key=os.getenv("LLM_API_KEY", "dummy-key"),
            llm_model=os.getenv("LLM_MODEL", os.getenv("LLM_MODEL_ID", "mock-code-model")),
            llm_timeout=int(os.getenv("LLM_TIMEOUT", "60")),
            max_steps=int(os.getenv("CODE_AGENT_MAX_STEPS", "10")),
            workspace=workspace_path,
            logs_dir=logs_dir,
        )
