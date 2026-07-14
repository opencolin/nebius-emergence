"""Verification pipeline orchestrator."""

from __future__ import annotations

from typing import Callable

from agents.alignment_checker import AlignmentChecker
from agents.intent_analyzer import IntentAnalyzer
from agents.report_builder import ReportBuilder
from agents.sql_analyzer import SQLAnalyzer
from agents.validation_runner import ValidationRunner
from models.verification import VerificationReport, VerificationRequest, VerificationState

PHASES = [
    ("Resolving business terms via CRAFT MCP...", "resolve_terms"),
    ("Understanding business question...", "intent"),
    ("Parsing SQL...", "parse"),
    ("Detecting joins & aggregations...", "analyze"),
    ("Comparing SQL to business intent...", "align"),
    ("Generating validation queries...", "hypothesize"),
    ("Executing validation via CRAFT MCP...", "execute"),
    ("Reasoning about findings...", "reason"),
    ("Building confidence score...", "score"),
    ("Generating report...", "report"),
]


class VerificationPipeline:
    def __init__(
        self,
        on_phase: Callable[[str, float], None] | None = None,
    ) -> None:
        self.on_phase = on_phase
        self.intent_analyzer = IntentAnalyzer()
        self.sql_analyzer = SQLAnalyzer()
        self.alignment_checker = AlignmentChecker()
        self.validation_runner = ValidationRunner()
        self.report_builder = ReportBuilder()

    def run(self, request: VerificationRequest) -> VerificationReport:
        state = VerificationState(request=request)
        steps = [
            self.intent_analyzer.run,
            self.sql_analyzer.run,
            self.alignment_checker.run,
            self.validation_runner.run,
            self.report_builder.run,
        ]
        total = len(PHASES)
        for i, (message, _) in enumerate(PHASES):
            if self.on_phase:
                self.on_phase(message, (i + 1) / total)
            state.current_phase = message
            state.phase_log.append(message)

        # Map phases to agent steps (group some UI phases per agent)
        self.intent_analyzer.run(state)
        if self.on_phase:
            self.on_phase(PHASES[2][0], 3 / total)
        self.sql_analyzer.run(state)
        if self.on_phase:
            self.on_phase(PHASES[4][0], 5 / total)
        self.alignment_checker.run(state)
        if self.on_phase:
            self.on_phase(PHASES[5][0], 6 / total)
        self.validation_runner.run(state)
        if self.on_phase:
            self.on_phase(PHASES[7][0], 8 / total)
        self.report_builder.run(state)
        if self.on_phase:
            self.on_phase("Complete", 1.0)

        if state.report is None:
            raise RuntimeError("Pipeline did not produce a report")
        return state.report
