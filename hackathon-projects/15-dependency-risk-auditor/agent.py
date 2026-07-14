"""CLI entrypoint and orchestration for the Dependency Risk Auditor.

The audit is LLM-orchestrated via Google ADK: an LlmAgent (Nebius Token Factory model) with
custom function-tools over a LOCKED Craft session (see llm.py / craft_client.py) selects a
few repos, extracts all their declared dependencies, checks each against deps.dev, and writes
the report. The model can only query via ask_data (natural language -> Craft generate_sql);
it never runs its own SQL. All logic lives in run(); the CLI and Streamlit UI both call it.
"""
import argparse
import asyncio
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from config import DEFAULT_QUESTION
from llm import run_audit


@dataclass
class RunResult:
    out_dir: str
    question: str
    report: str
    notes: list[str] = field(default_factory=list)
    chart_paths: list[str] = field(default_factory=list)
    sql_log: list[tuple[str, str]] = field(default_factory=list)
    collected: list[dict] = field(default_factory=list)


def run_dir(ts: str, base: str = "runs") -> str:
    return os.path.join(os.path.dirname(__file__), base, f"audit_{ts}")


def write_outputs(out_dir: str, outcome, question: str) -> None:
    with open(os.path.join(out_dir, "report.md"), "w") as f:
        f.write(f"# Dependency Risk Audit\n\n**Question:** {question}\n\n---\n\n{outcome.report}\n")
    with open(os.path.join(out_dir, "reasoning_trace.md"), "w") as f:
        f.write("# Reasoning trace (the model's own notes, in order)\n\n")
        for i, note in enumerate(outcome.notes, 1):
            f.write(f"{i}. {note}\n")
    with open(os.path.join(out_dir, "sql_queries.txt"), "w") as f:
        for label, sql in outcome.sql_log:
            f.write(f"-- {label}\n{sql}\n\n")
    with open(os.path.join(out_dir, "tool_calls.txt"), "w") as f:
        for name, detail in outcome.tool_log:
            f.write(f"{name}: {detail}\n")
    with open(os.path.join(out_dir, "timings.txt"), "w") as f:
        f.write("# Per ask_data call: Craft phase breakdown (seconds)\n\n")
        for t in outcome.timings:
            f.write(
                f"[{t.get('connection')}] gen_sql={t.get('generate_sql_s')} "
                f"exec={t.get('execute_query_s')} fetch={t.get('get_result_page_s')} "
                f"total={t.get('craft_total_s')}  ::  {t.get('question')}\n"
            )
    with open(os.path.join(out_dir, "raw_data.json"), "w") as f:
        json.dump(outcome.collected, f, indent=2)


async def run(
    question: str,
    on_event: Callable[[str, str], None] | None = None,
) -> RunResult:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = run_dir(ts)
    os.makedirs(out_dir, exist_ok=True)

    if on_event:
        on_event("status", "Starting audit…")
    outcome = await run_audit(question, out_dir, on_event=on_event)

    write_outputs(out_dir, outcome, question)
    if on_event:
        on_event("status", "Done")
    return RunResult(
        out_dir=out_dir,
        question=question,
        report=outcome.report,
        notes=outcome.notes,
        chart_paths=outcome.chart_paths,
        sql_log=outcome.sql_log,
        collected=outcome.collected,
    )


def _cli_event(kind: str, detail: str) -> None:
    prefix = {"note": "💭", "tool": "→", "status": "•"}.get(kind, "•")
    print(f"{prefix} {detail}")


def main():
    parser = argparse.ArgumentParser(description="Dependency Risk Auditor")
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION,
                        help="The audit scope / question to investigate.")
    args = parser.parse_args()
    result = asyncio.run(run(args.question, on_event=_cli_event))
    print("\n" + "=" * 70 + "\n")
    print(result.report)
    print(f"\nOutputs in: {result.out_dir}")


if __name__ == "__main__":
    main()
