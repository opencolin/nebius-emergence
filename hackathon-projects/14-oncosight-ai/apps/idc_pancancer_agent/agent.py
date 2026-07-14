"""CLI and orchestration for the IDC / PanCancer data science agent."""
import argparse
import asyncio
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from . import config
from .config import DatasetTarget
from .craft_client import CraftClient
from .llm import run_investigation
from .tools import ToolExecutor


DEFAULT_QUESTION = (
    "Explore IDC and PANCANCER_ATLAS_1. What are these datasets about, what tables and "
    "variables do they contain, and what cancer data science analyses are possible?"
)


@dataclass
class RunResult:
    out_dir: str
    question: str
    report: str
    targets: dict[str, DatasetTarget] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    chart_paths: list[str] = field(default_factory=list)
    sql_log: list[tuple[str, str, str]] = field(default_factory=list)
    collected: list[dict] = field(default_factory=list)


def run_dir(timestamp: str, base: str | None = None) -> str:
    base_dir = base or os.path.join(os.path.dirname(__file__), "runs")
    return os.path.join(base_dir, f"investigation_{timestamp}")


def write_outputs(out_dir: str, result_report: str, question: str, executor, targets) -> None:
    with open(os.path.join(out_dir, "report.md"), "w") as f:
        f.write(f"# IDC / PanCancer Investigation\n\n**Question:** {question}\n\n---\n\n{result_report}\n")
    with open(os.path.join(out_dir, "dataset_targets.json"), "w") as f:
        json.dump({alias: target.__dict__ for alias, target in targets.items()}, f, indent=2)
    with open(os.path.join(out_dir, "reasoning_trace.md"), "w") as f:
        f.write("# Reasoning trace\n\n")
        for i, note in enumerate(executor.notes, 1):
            f.write(f"{i}. {note}\n")
    with open(os.path.join(out_dir, "sql_queries.txt"), "w") as f:
        for dataset, label, sql in executor.sql_log:
            f.write(f"-- [{dataset}] {label}\n{sql}\n\n")
    with open(os.path.join(out_dir, "raw_data.json"), "w") as f:
        json.dump(executor.collected, f, indent=2)


async def run(
    question: str,
    *,
    targets: dict[str, DatasetTarget] | None = None,
    on_event: Callable[[str, str], None] | None = None,
    output_base_dir: str | None = None,
) -> RunResult:
    targets = targets or config.default_targets()
    config.validate_targets(targets)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = run_dir(timestamp, output_base_dir)
    os.makedirs(out_dir, exist_ok=True)

    if on_event:
        on_event("status", "Starting biomedical data science investigation")
    async with CraftClient() as client:
        executor = ToolExecutor(client, out_dir, targets)
        report = await run_investigation(executor, question, on_event=on_event)

    write_outputs(out_dir, report, question, executor, targets)
    if on_event:
        on_event("status", "Done")
    return RunResult(
        out_dir=out_dir,
        question=question,
        report=report,
        targets=targets,
        notes=executor.notes,
        chart_paths=executor.chart_paths,
        sql_log=executor.sql_log,
        collected=executor.collected,
    )


def _cli_event(kind: str, detail: str) -> None:
    prefix = {"note": "note", "tool": "tool", "status": "status"}.get(kind, "event")
    print(f"{prefix}: {detail}")


def main():
    parser = argparse.ArgumentParser(description="IDC / PanCancer data science agent")
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--connection", default=config.DEFAULT_CONNECTION_SLUG)
    args = parser.parse_args()
    targets = config.default_targets(args.connection)
    result = asyncio.run(run(args.question, targets=targets, on_event=_cli_event))
    print("\n" + "=" * 70 + "\n")
    print(result.report)
    print(f"\nOutputs in: {result.out_dir}")


if __name__ == "__main__":
    main()
