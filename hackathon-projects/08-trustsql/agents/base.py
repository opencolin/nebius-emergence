"""Agent base protocol."""

from __future__ import annotations

from typing import Protocol

from models.verification import VerificationState


class BaseAgent(Protocol):
    name: str

    def run(self, state: VerificationState) -> VerificationState: ...
