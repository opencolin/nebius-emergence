"""ADK agent construction + the run loop.

The model is a Nebius Token Factory model (via ADK's LiteLlm wrapper). The tools are custom
ADK function-tools backed by our own CraftClient session.

The data-query tool is `run_sql`: the model writes a read-only SELECT itself (from the
pre-seeded schema in the system instruction) and we run it directly via Craft's execute_query
-> get_result_page. This deliberately BYPASSES Craft's generate_sql, which measured ~107s per
call and was the whole bottleneck. execute_query only accepts SELECTs, so the blast radius is
read-only. Schema-discovery tools (search_schema/get_schema/sample_data) remain for fallback.
"""
import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

import config
from charts import render_chart
from craft_client import CraftClient, MCPResponseError
from prompts import system_instruction

APP_NAME = "dependency_risk_agent"
USER_ID = "local_user"

# Cap rows returned INTO the model's context per ask_data call (the full set is still saved
# to raw_data.json). Keeps a single big result from blowing the context window.
_MODEL_ROW_CAP = 200


@dataclass
class AuditOutcome:
    report: str = ""
    notes: list[str] = field(default_factory=list)
    tool_log: list[tuple[str, str]] = field(default_factory=list)
    sql_log: list[tuple[str, str]] = field(default_factory=list)  # (label incl. connection, sql)
    collected: list[dict] = field(default_factory=list)  # {question, columns, rows}
    chart_paths: list[str] = field(default_factory=list)
    timings: list[dict] = field(default_factory=list)  # per ask_data: phase breakdown


async def _with_retry(fn, *, attempts: int = 7, base_delay: float = 1.0, max_delay: float = 20.0):
    """Retry on transient MCPResponseError (em-runtime's result endpoints intermittently
    return an error shape for tens of seconds). Exponential backoff, then re-raise."""
    last = None
    for i in range(attempts):
        try:
            return await fn()
        except MCPResponseError as e:
            last = e
            if i < attempts - 1:
                await asyncio.sleep(min(base_delay * (2 ** i), max_delay))
    raise last


def build_tools(client: CraftClient, outcome: AuditOutcome, out_dir: str, emit: Callable):
    """Build the ADK function-tools as closures over the live client + outcome capture.

    Each tool records its own side effects (notes, sql, rows, charts) and emits a live-trace
    event, so the run loop itself doesn't need to parse tool events.
    """

    async def note(thought: str) -> str:
        """Record your current reasoning for the user to see live: the hypothesis you're
        about to test, what a result implies, or why you're pivoting. Call this BEFORE each
        investigative step. Does not query anything.

        Args:
            thought: your reasoning, stated specifically.
        """
        outcome.notes.append(thought)
        emit("note", thought)
        return "noted"

    async def search_schema(connection: str, query: str) -> str:
        """Find tables/columns by keyword within one connection when you don't know where
        something lives. Returns matching entities with their fully-qualified names.

        Args:
            connection: "github_repos" or "deps_dev".
            query: keyword(s), e.g. "advisories" or "file contents".
        """
        emit("tool", f"Using Craft MCP to search the {connection} schema for: {query}")
        outcome.tool_log.append(("search_schema", f"[{connection}] {query}"))
        try:
            return json.dumps(await client.search_schema(connection, query))
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    async def get_schema(connection: str, fqn: str) -> str:
        """Read a table's columns, types, and definitions (or a database/schema's children).
        Pass the exact fully-qualified name from a search_schema result.

        Args:
            connection: "github_repos" or "deps_dev".
            fqn: fully-qualified name, e.g. "github-repos-4a0624fc.GITHUB_REPOS.GITHUB_REPOS.SAMPLE_CONTENTS".
        """
        emit("tool", f"Using Craft MCP to read the {connection} table: {fqn.split('.')[-1]}")
        outcome.tool_log.append(("get_schema", f"[{connection}] {fqn}"))
        try:
            return json.dumps(await client.get_schema(connection, fqn))
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    async def sample_data(connection: str, table_fqn: str, limit: int = 5) -> str:
        """Peek at a few real rows of a table to understand values/formats. table_fqn is
        3-part: DATABASE.SCHEMA.TABLE (no connection slug prefix).

        Args:
            connection: "github_repos" or "deps_dev".
            table_fqn: 3-part name, e.g. "GITHUB_REPOS.GITHUB_REPOS.SAMPLE_CONTENTS".
            limit: number of rows to preview (default 5).
        """
        emit("tool", f"Using Craft MCP to sample rows from {connection}: {table_fqn.split('.')[-1]}")
        outcome.tool_log.append(("sample_data", f"[{connection}] {table_fqn}"))
        try:
            return json.dumps(await client.sample_data(connection, table_fqn, limit))
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    async def run_sql(connection: str, sql: str) -> str:
        """Run a read-only SELECT you wrote yourself against a connection, returning columns
        and rows. This is the FAST query path — it runs your SQL directly and skips Craft's
        slow generate_sql. Write the SQL from the schema and quoting rules in your
        instructions (identifiers are case-sensitive and double-quoted). Only SELECT is
        allowed. If you get an error back, read it and fix the SQL. Batch aggressively: one
        SELECT with a big IN-list beats many small ones.

        Args:
            connection: "github_repos" or "deps_dev".
            sql: a single read-only SELECT statement.
        """
        preview = " ".join(sql.split())
        short = preview if len(preview) <= 90 else preview[:87] + "..."
        emit("tool", f"Using Craft MCP to query {connection}: {short}")
        outcome.tool_log.append(("run_sql", f"[{connection}] {preview}"))
        try:
            result = await _with_retry(lambda: client.run_sql(connection, sql))
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"
        outcome.sql_log.append((f"[{connection}]", result.sql or sql))
        outcome.collected.append(
            {"sql": sql, "connection": connection,
             "columns": result.columns, "rows": result.rows}
        )
        t = result.timings
        if t:
            outcome.timings.append({"sql": preview, "connection": connection, **t})
            emit(
                "status",
                f"⏱ Craft MCP {t['craft_total_s']}s = execute {t['execute_query_s']}s + "
                f"fetch {t['get_result_page_s']}s ({len(result.rows)} rows)",
            )
        capped = result.rows[:_MODEL_ROW_CAP]
        payload = {"columns": result.columns, "rows": capped, "total_rows": len(result.rows)}
        if len(result.rows) > _MODEL_ROW_CAP:
            payload["note"] = f"showing first {_MODEL_ROW_CAP} of {len(result.rows)} rows"
        return json.dumps(payload)

    async def make_chart(chart_type: str, data: list, options: dict) -> str:
        """Build a chart from rows you collected and save it as a PNG in the run folder. Use
        it for the findings worth showing (e.g. per-repo vulnerable/clean/unchecked counts).

        Args:
            chart_type: e.g. "bar", "pie", "line".
            data: list of row objects, e.g. [{"repo": "x", "vulnerable": 2, "clean": 5}, ...].
            options: dict with title / x_label / y_label / etc.
        """
        # The model (via LiteLLM/Nebius) sometimes passes object/array args as JSON STRINGS
        # rather than parsed structures — coerce defensively so a chart never crashes the run.
        try:
            if isinstance(options, str):
                options = json.loads(options) if options.strip() else {}
            if not isinstance(options, dict):
                options = {}
            if isinstance(data, str):
                data = json.loads(data)
            if not isinstance(data, list):
                return "ERROR: 'data' must be a list of row objects."
            title = options.get("title", chart_type)
            emit("tool", f"Using Craft MCP to build a chart: {title}")
            outcome.tool_log.append(("make_chart", title))
            figure = await client.chart(chart_type, data, options)
            idx = len(outcome.chart_paths) + 1
            path = os.path.join(out_dir, f"chart_{idx}.png")
            render_chart(figure, path)
            outcome.chart_paths.append(path)
            return f"Chart saved as {os.path.basename(path)}"
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    return [note, search_schema, get_schema, sample_data, run_sql, make_chart]


def _make_model() -> LiteLlm:
    return LiteLlm(
        model=f"openai/{config.NEBIUS_MODEL}",
        api_base=config.NEBIUS_API_BASE,
        api_key=config.NEBIUS_API_KEY,
    )


def build_agent(client: CraftClient, outcome: AuditOutcome, out_dir: str, emit: Callable) -> LlmAgent:
    return LlmAgent(
        name="dependency_risk_auditor",
        model=_make_model(),
        instruction=system_instruction(),
        description="Audits GitHub repo dependencies against deps.dev advisory data via Craft MCP.",
        tools=build_tools(client, outcome, out_dir, emit),
    )


def _part_text(parts) -> str:
    return "".join(p.text for p in (parts or []) if getattr(p, "text", None))


_TOOL_CALL_RE = re.compile(
    r"^\s*(run_sql|make_chart|search_schema|get_schema|sample_data|note)\s*\(", re.I
)


def _looks_like_tool_call(text: str) -> bool:
    """The weaker model sometimes emits its next tool call as PLAIN TEXT instead of a real
    function call; ADK then ends the turn and that text becomes the 'report'. Detect that so
    we never present a raw tool call as the final report."""
    return bool(_TOOL_CALL_RE.match(text or ""))


def _build_digest(outcome: "AuditOutcome", agent_text: str) -> str:
    """A compact, bounded transcript of everything gathered via Craft MCP, for the compose
    step to write the report from — rows are truncated so manifest blobs don't blow the prompt."""
    parts: list[str] = []
    if outcome.notes:
        parts.append("MODEL NOTES:\n" + "\n".join(f"- {n}" for n in outcome.notes))
    for i, c in enumerate(outcome.collected, 1):
        cols = c.get("columns") or []
        rows = c.get("rows") or []
        shown = rows[:40]
        row_lines = [" | ".join(str(x)[:200] for x in r) for r in shown]
        parts.append(
            f"QUERY {i} [{c.get('connection')}]: {c.get('sql', '')}\n"
            f"columns: {cols}\n"
            f"rows ({len(rows)} total, showing {len(shown)}):\n" + "\n".join(row_lines)
        )
    if agent_text and not _looks_like_tool_call(agent_text):
        parts.append("MODEL'S DRAFT NARRATIVE:\n" + agent_text[:2000])
    return "\n\n".join(parts)[:20000]


_COMPOSE_INSTRUCTION = (
    "The tool phase is over — do NOT call any tools or output any tool-call syntax. Using "
    "ONLY the data below (already retrieved via Craft MCP), write the FINAL markdown report.\n\n"
    "ANTI-HALLUCINATION — this is critical:\n"
    "- NEVER invent package names, versions, ecosystems, or advisories. Every package you "
    "list MUST literally appear in the manifest 'content' present in the data below.\n"
    "- If a repo's manifest CONTENT was not retrieved (you only have its name/path), do NOT "
    "list any dependencies for it. Instead write one row: | (manifest identified, content "
    "not retrieved) | - | - | UNCHECKED | - |. Never fill in placeholder packages like "
    "express/lodash/react unless they actually appear in the data.\n"
    "- A package's Status is CLEAN or VULNERABLE ONLY if a deps_dev advisory_count for it is "
    "in the data below. Otherwise it is UNCHECKED.\n\n"
    "REQUIRED structure:\n"
    "- **Answer** — repos audited, total dependencies actually checked against deps_dev, and "
    "how many vulnerable / clean / unchecked.\n"
    "- **Per-repo analysis** — for EACH repository, a heading and a row-by-row markdown table: "
    "| Package | Version | Ecosystem | Status | Advisory |.\n"
    "- **Recommendation** — for vulnerable ones, what to do; for unchecked ones, how to close "
    "the gap.\n"
    "- **Caveats** — sample-size and ecosystem-coverage limits, and if the tool phase stopped "
    "early (few queries in the data), say so plainly.\n\n"
    "Cite only facts present in the data below.\n\n=== DATA RETRIEVED VIA CRAFT MCP ===\n"
)


async def _compose_report(outcome: "AuditOutcome", agent_text: str) -> str:
    """Final report is ALWAYS composed from the gathered data by a separate, tools-off model
    call. This guarantees a structured report with per-repo row-by-row tables even when the
    agentic loop stalled or emitted a tool call as text."""
    import litellm

    messages = [
        {"role": "system", "content": system_instruction()},
        {"role": "user", "content": _COMPOSE_INSTRUCTION + _build_digest(outcome, agent_text)},
    ]
    resp = await litellm.acompletion(
        model=f"openai/{config.NEBIUS_MODEL}",
        api_base=config.NEBIUS_API_BASE,
        api_key=config.NEBIUS_API_KEY,
        messages=messages,
        temperature=0.2,
        max_tokens=4000,
    )
    return (resp.choices[0].message.content or "").strip()


async def run_audit(
    question: str,
    out_dir: str,
    *,
    on_event: Callable[[str, str], None] | None = None,
) -> AuditOutcome:
    """Open a locked Craft session, build the ADK agent over it, and drive the loop until the
    model stops calling tools. Tool side effects are captured inside the tools; the final
    report is always composed from the gathered data (see _compose_report).
    """
    # Prefix each event with the wall-clock gap since the previous one. The gap BEFORE a
    # "tool" event is essentially the model's turn to decide + emit that call (plus ADK
    # overhead); the ⏱ status AFTER a tool shows how long Craft itself took. Together they
    # decompose each step into model-time vs. Craft-time.
    last = [time.perf_counter()]

    def emit(kind: str, detail: str) -> None:
        now = time.perf_counter()
        gap = now - last[0]
        last[0] = now
        if on_event:
            on_event(kind, f"(+{gap:.1f}s) {detail}")

    outcome = AuditOutcome()
    async with CraftClient() as client:
        agent = build_agent(client, outcome, out_dir, emit)
        session_service = InMemorySessionService()
        session = await session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
        runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)
        message = types.Content(role="user", parts=[types.Part(text=question)])

        agent_text = ""
        async for event in runner.run_async(
            user_id=USER_ID, session_id=session.id, new_message=message
        ):
            parts = getattr(event.content, "parts", None) if event.content else None
            if event.is_final_response():
                text = _part_text(parts)
                if text.strip():
                    agent_text = text

    # Always compose the final report from the data gathered — never present the agent's raw
    # last message (which may be a tool call emitted as text) as the report.
    emit("status", "Composing the final report from data gathered via Craft MCP…")
    try:
        outcome.report = await _compose_report(outcome, agent_text)
    except Exception as e:
        emit("status", f"Report composition failed ({type(e).__name__}: {e}).")
        # Fall back to the agent's own text only if it's a real narrative, not a tool call.
        outcome.report = agent_text if (agent_text and not _looks_like_tool_call(agent_text)) else (
            "Report composition failed and the agent did not produce a usable final message. "
            "See the collected data / SQL log for what was retrieved."
        )
    return outcome
