"""Configuration helpers.

The assignment requires that model settings come from environment variables and
that API keys are never hard-coded. This module keeps that rule in one place.

The module also loads a .env file from the workspace as a convenience so that
API keys and model settings can be stored in a file rather than set manually
in every terminal session.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


def _load_dotenv(dotenv_path: Path) -> None:
    """Load key=value pairs from a .env file into os.environ.

    Only sets variables that are not already present in the environment,
    so existing env vars take precedence over .env file values.
    """
    if not dotenv_path.is_file():
        return
    for line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        # Skip blank lines and comments
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Config:
    """Runtime configuration for Mini Code Agent."""

    llm_mode: str = "mock"
    llm_base_url: str = "http://localhost:4000/v1"
    llm_api_key: str = "dummy-key"
    llm_model: str = "mock-code-model"
    llm_timeout: int = 60
    max_steps: int = 20
    workspace: Path = Path(".")
    logs_dir: Path = Path("logs")

    @classmethod
    def from_env(cls, workspace: str | Path = ".") -> "Config":
        workspace_path = Path(workspace).resolve()
        logs_dir = Path(os.getenv("CODE_AGENT_LOG_DIR", "logs"))
        if not logs_dir.is_absolute():
            logs_dir = workspace_path / logs_dir

        # Auto-load .env — try workspace, then cwd, then search up from workspace
        _load_dotenv(workspace_path / ".env")
        cwd = Path.cwd()
        if cwd != workspace_path:
            _load_dotenv(cwd / ".env")
        # Also try searching upward from workspace for a .env (project root)
        for parent in workspace_path.parents:
            if (parent / ".env").is_file():
                _load_dotenv(parent / ".env")
                break

        return cls(
            llm_mode=os.getenv("LLM_MODE", "mock").strip().lower(),
            llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:4000/v1"),
            llm_api_key=os.getenv("LLM_API_KEY", "dummy-key"),
            llm_model=os.getenv("LLM_MODEL", os.getenv("LLM_MODEL_ID", "mock-code-model")),
            llm_timeout=int(os.getenv("LLM_TIMEOUT", "60")),
            max_steps=int(os.getenv("CODE_AGENT_MAX_STEPS", "20")),
            workspace=workspace_path,
            logs_dir=logs_dir,
        )
