"""Base agent abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Agent(ABC):
    """Small base class shared by teaching agents."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def run(self, task: str) -> str:
        """Run one task and return the final answer."""
