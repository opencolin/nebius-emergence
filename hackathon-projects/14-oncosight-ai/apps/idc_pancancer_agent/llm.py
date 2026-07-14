"""LLM-driven investigation loop for the IDC / PanCancer agent."""
from typing import Callable

from apps.seller_delivery_agent.llm import DEFAULT_ANTHROPIC_MODEL, make_client

from . import prompts
from .tools import TOOL_DEFINITIONS


def _text_of(message) -> str:
    return "".join(block.text for block in message.content if block.type == "text")


async def run_investigation(
    executor,
    question: str,
    *,
    model: str | None = None,
    max_turns: int = 70,
    on_event: Callable[[str, str], None] | None = None,
) -> str:
    def emit(kind: str, detail: str) -> None:
        if on_event:
            on_event(kind, detail)

    client = make_client()
    model_name = model or getattr(client, "default_model", DEFAULT_ANTHROPIC_MODEL)
    system = prompts.system_prompt()
    messages = [{"role": "user", "content": prompts.user_message(question)}]

    for _ in range(max_turns):
        resp = client.messages.create(
            model=model_name,
            max_tokens=8000,
            system=system,
            thinking={"type": "disabled"},
            tools=TOOL_DEFINITIONS,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})
        tool_uses = [block for block in resp.content if block.type == "tool_use"]
        if not tool_uses:
            report = _text_of(resp)
            if report.strip():
                return report
            emit("status", "Composing final report")
            return _compose_report(client, model_name, system, messages)

        truncated = resp.stop_reason == "max_tokens"
        tool_results = []
        for block in tool_uses:
            if truncated:
                result = "ERROR: response truncated before the tool call completed; retry."
            elif block.name == "note":
                thought = block.input.get("thought", "")
                emit("note", thought)
                result = await executor.run("note", block.input)
            else:
                emit("tool", f"{block.name}: {_summarize_input(block.name, block.input)}")
                result = await executor.run(block.name, block.input)
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
        messages.append({"role": "user", "content": tool_results})

    emit("status", "Composing report after reaching turn budget")
    return _compose_report(client, model_name, system, messages)


def _compose_report(client, model, system, messages) -> str:
    resp = client.messages.create(
        model=model,
        max_tokens=8000,
        system=system,
        thinking={"type": "disabled"},
        messages=messages
        + [
            {
                "role": "user",
                "content": (
                    "Stop investigating and write the final report now. Do not call tools. "
                    "Use the required Answer, Dataset Map, Variables Found, Evidence, "
                    "Next Analyses, and Caveats sections."
                ),
            }
        ],
    )
    return _text_of(resp)


def _summarize_input(name: str, tool_input: dict) -> str:
    dataset = tool_input.get("dataset")
    prefix = f"{dataset}: " if dataset else ""
    if name == "search_schema":
        return prefix + tool_input.get("query", "")
    if name == "get_schema":
        return prefix + tool_input.get("fqn", "").split(".")[-1]
    if name == "sample_data":
        return prefix + tool_input.get("table_fqn", "").split(".")[-1]
    if name == "generate_sql":
        question = tool_input.get("question", "")
        return prefix + (question if len(question) <= 90 else question[:87] + "...")
    if name == "execute_query":
        return prefix + "running query"
    if name == "get_result_page":
        return "reading results"
    if name == "generate_plotly_chart":
        options = tool_input.get("options") or {}
        return options.get("title", tool_input.get("chart_type", "chart"))
    if name == "list_configured_datasets":
        return "configured targets"
    return ""
