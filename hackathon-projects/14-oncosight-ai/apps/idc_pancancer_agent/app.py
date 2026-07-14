"""Streamlit UI for the IDC / PanCancer data science agent.

Run with:
    streamlit run apps/idc_pancancer_agent/app.py
"""
import asyncio
import json
import os
import sys
import traceback
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import streamlit as st
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from apps.idc_pancancer_agent import config
from apps.idc_pancancer_agent.agent import DEFAULT_QUESTION, run
from apps.idc_pancancer_agent.config import DatasetTarget, make_target
from apps.idc_pancancer_agent.craft_auth import build_oauth_provider
from apps.idc_pancancer_agent.discovery import (
    choose_connection_for_dataset,
    choose_schema_for_dataset,
    extract_connection_candidates,
    extract_schema_children,
    metadata_is_resolved,
    preview_payload,
)
from apps.seller_delivery_agent.llm import make_client


EXAMPLE_QUESTIONS = [
    DEFAULT_QUESTION,
    "Profile IDC: what imaging collections, modalities, body parts, and patient/study/series counts are available?",
    "Profile PANCANCER_ATLAS_1: what cancer types, clinical variables, molecular variables, and outcome variables are available?",
    "Find candidate join keys or shared concepts between IDC and PANCANCER_ATLAS_1. Do not claim linkage unless the schema supports it.",
    "Build a first-pass radiogenomics cohort proposal for lung cancer using the variables available in these datasets.",
]


def _terminal_log(message: str) -> None:
    print(f"[IDC Demo] {message}", flush=True)


def _markdown_table(rows: list[dict], columns: list[str]) -> str:
    if not rows:
        return ""
    header = "| " + " | ".join(columns) + " |"
    divider = "| " + " | ".join("---" for _ in columns) + " |"
    body = []
    for row in rows:
        body.append("| " + " | ".join(_table_cell(row.get(column, "")) for column in columns) + " |")
    return "\n".join([header, divider, *body])


def _table_cell(value) -> str:
    text = str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _session_or_env(session_key: str, env_key: str, default: str = "") -> str:
    return st.session_state.get(session_key, os.environ.get(env_key, default))


def _ensure_session_default(session_key: str, env_key: str, default: str = "") -> None:
    if session_key not in st.session_state:
        st.session_state[session_key] = os.environ.get(env_key, default)


def _set_env_from_session(env_key: str, session_key: str) -> None:
    value = str(st.session_state.get(session_key, "")).strip()
    if value:
        os.environ[env_key] = value


def _apply_llm_settings() -> None:
    provider_label = st.session_state.get("llm_provider_choice", "Nebius Token Factory")
    os.environ["LLM_PROVIDER"] = "anthropic" if provider_label == "Anthropic" else "nebius"
    _set_env_from_session("NEBIUS_MODEL", "nebius_model")
    _set_env_from_session("NEBIUS_TOKEN_FACTORY_URL", "nebius_token_factory_url")
    _set_env_from_session("NEBIUS_TOKEN_FACTORY_API_KEY", "nebius_token_factory_key")
    _set_env_from_session("NEBIUS_API_BASE_URL", "nebius_api_base_url")


def _llm_provider() -> str:
    return os.environ.get("LLM_PROVIDER", "nebius").lower().replace("-", "_")


def _has_llm_auth() -> bool:
    provider = _llm_provider()
    if provider in {"nebius", "token_factory", "nebius_token_factory"}:
        if _llm_settings_errors():
            return False
        return bool(
            os.environ.get("NEBIUS_MODEL")
            and (
                os.environ.get("NEBIUS_API_KEY")
                or os.environ.get("NEBIUS_TOKEN_FACTORY_URL")
                or os.environ.get("TOKEN_FACTORY_URL")
            )
        )
    return bool(
        os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("ANTHROPIC_VERTEX_PROJECT_ID")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
    )


def _llm_auth_hint() -> str:
    if _llm_provider() in {"nebius", "token_factory", "nebius_token_factory"}:
        return (
            "Set NEBIUS_MODEL and either NEBIUS_TOKEN_FACTORY_URL or NEBIUS_API_KEY. "
            "Set NEBIUS_API_BASE_URL only if your Token Factory response does not provide a base URL."
        )
    return "Set ANTHROPIC_API_KEY, or configure Anthropic on Vertex AI."


def _llm_settings_errors() -> list[str]:
    if _llm_provider() not in {"nebius", "token_factory", "nebius_token_factory"}:
        return []

    errors = []
    token_factory_url = os.environ.get("NEBIUS_TOKEN_FACTORY_URL") or os.environ.get("TOKEN_FACTORY_URL", "")
    api_base_url = os.environ.get("NEBIUS_API_BASE_URL", "")
    for label, value in (
        ("Token Factory URL", token_factory_url),
        ("API base URL", api_base_url),
    ):
        if value and not _is_http_url(value):
            errors.append(f"{label} must start with http:// or https:// and include a host.")
    return errors


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _apply_craft_settings() -> None:
    _set_env_from_session("CRAFT_PROJECT_ID", "craft_project_id")
    _set_env_from_session("IDC_CONNECTION_SLUG", "idc_connection_slug")
    _set_env_from_session("PANCANCER_CONNECTION_SLUG", "pancancer_connection_slug")
    _set_env_from_session("IDC_TABLE_SCHEMA", "idc_table_schema")
    _set_env_from_session("PANCANCER_TABLE_SCHEMA", "pancancer_table_schema")


def _session_value(key: str, default: str) -> str:
    value = str(st.session_state.get(key, "")).strip()
    return value or default


def _project_suffix() -> str:
    project_id = os.environ.get("CRAFT_PROJECT_ID") or getattr(config, "PROJECT_ID", "")
    return (project_id or "1f7e14d8").split("-")[0]


def _default_idc_connection_slug() -> str:
    return (
        os.environ.get("IDC_CONNECTION_SLUG")
        or os.environ.get("CRAFT_CONNECTION_SLUG")
        or getattr(config, "DEFAULT_IDC_CONNECTION_SLUG", f"idc-{_project_suffix()}")
    )


def _default_pancancer_connection_slug() -> str:
    return (
        os.environ.get("PANCANCER_CONNECTION_SLUG")
        or os.environ.get("CRAFT_CONNECTION_SLUG")
        or getattr(
            config,
            "DEFAULT_PANCANCER_CONNECTION_SLUG",
            f"pancancer-atlas-1-{_project_suffix()}",
        )
    )


def _default_scope_fqn(connection: str, database: str) -> str:
    return f"{connection}.{database}" if connection and database else ""


def _build_targets() -> dict[str, DatasetTarget]:
    idc_connection = _session_value("idc_connection_slug", _default_idc_connection_slug())
    idc_database = _session_value("idc_database", "IDC")
    pancancer_connection = _session_value(
        "pancancer_connection_slug", _default_pancancer_connection_slug()
    )
    pancancer_database = _session_value("pancancer_database", "PANCANCER_ATLAS_1")
    return {
        "IDC": make_target(
            alias="IDC",
            connection=idc_connection,
            database=idc_database,
            schema=_session_value("idc_schema", idc_database),
            schema_fqn=_session_value("idc_schema_fqn", _default_scope_fqn(idc_connection, idc_database)),
            table_schema=_session_value("idc_table_schema", ""),
        ),
        "PANCANCER_ATLAS_1": make_target(
            alias="PANCANCER_ATLAS_1",
            connection=pancancer_connection,
            database=pancancer_database,
            schema=_session_value("pancancer_schema", pancancer_database),
            schema_fqn=_session_value(
                "pancancer_schema_fqn",
                _default_scope_fqn(pancancer_connection, pancancer_database),
            ),
            table_schema=_session_value("pancancer_table_schema", ""),
        ),
    }


async def _check_connection() -> str:
    _apply_craft_settings()
    auth = await build_oauth_provider()
    async with streamablehttp_client(config.MCP_URL, auth=auth, headers=config.headers()) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            result = await session.call_tool("hello_world", {})
            return result.content[0].text


async def _list_tools() -> list[str]:
    _apply_craft_settings()
    auth = await build_oauth_provider()
    async with streamablehttp_client(config.MCP_URL, auth=auth, headers=config.headers()) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = await session.list_tools()
            return [tool.name for tool in tools.tools]


async def _list_data_connections() -> tuple[list[dict[str, str]], str]:
    _apply_craft_settings()
    auth = await build_oauth_provider()
    async with streamablehttp_client(config.MCP_URL, auth=auth, headers=config.headers()) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            result = await session.call_tool("list_data_connections", {})
            payload = _tool_result_payload(result)
            return extract_connection_candidates(payload), preview_payload(payload)


async def _verify_biomedical_data_access() -> dict:
    _apply_craft_settings()
    _terminal_log("Starting CRAFT IDC/PANCANCER access verification")
    auth = await build_oauth_provider()
    async with streamablehttp_client(config.MCP_URL, auth=auth, headers=config.headers()) as (r, w, _):
        async with ClientSession(r, w) as session:
            await session.initialize()
            _terminal_log("CRAFT MCP session initialized")
            hello = await session.call_tool("hello_world", {})
            connections_result = await session.call_tool("list_data_connections", {})
            payload = _tool_result_payload(connections_result)
            candidates = extract_connection_candidates(payload)
            _terminal_log(f"Discovered {len(candidates)} CRAFT data connection candidates")
            idc_choice = choose_connection_for_dataset(candidates, "IDC")
            pancancer_choice = choose_connection_for_dataset(candidates, "PANCANCER_ATLAS_1")

            idc_connection = (idc_choice or {}).get("slug") or _default_idc_connection_slug()
            pancancer_connection = (
                (pancancer_choice or {}).get("slug") or _default_pancancer_connection_slug()
            )
            targets = {
                "IDC": make_target(
                    alias="IDC",
                    connection=idc_connection,
                    database=_session_value("idc_database", "IDC"),
                    schema=_session_value("idc_schema", "IDC"),
                    schema_fqn=_session_value(
                        "idc_schema_fqn",
                        _default_scope_fqn(idc_connection, _session_value("idc_database", "IDC")),
                    ),
                    table_schema=_session_value("idc_table_schema", ""),
                ),
                "PANCANCER_ATLAS_1": make_target(
                    alias="PANCANCER_ATLAS_1",
                    connection=pancancer_connection,
                    database=_session_value("pancancer_database", "PANCANCER_ATLAS_1"),
                    schema=_session_value("pancancer_schema", "PANCANCER_ATLAS_1"),
                    schema_fqn=_session_value(
                        "pancancer_schema_fqn",
                        _default_scope_fqn(
                            pancancer_connection,
                            _session_value("pancancer_database", "PANCANCER_ATLAS_1"),
                        ),
                    ),
                    table_schema=_session_value("pancancer_table_schema", ""),
                ),
            }

            checks = {}
            for alias, target in targets.items():
                _terminal_log(f"Verifying {alias}: connection={target.connection}, scope={target.schema_fqn}")
                schema_result = await session.call_tool(
                    "get_schema",
                    {
                        "connection": target.connection,
                        "fqn": target.schema_fqn,
                        "include_children": True,
                    },
                )
                schema_payload = _tool_result_payload(schema_result)
                child_schemas = extract_schema_children(schema_payload)
                selected_schema = choose_schema_for_dataset(child_schemas, alias)
                if selected_schema and not target.table_schema:
                    target = make_target(
                        alias=target.alias,
                        connection=target.connection,
                        database=target.database,
                        schema=target.schema,
                        schema_fqn=target.schema_fqn,
                        table_schema=selected_schema["name"],
                    )
                    targets[alias] = target
                search_result = await session.call_tool(
                    "search_schema",
                    {"connection": target.connection, "query": "patient", "limit": 3},
                )
                search_payload = _tool_result_payload(search_result)
                checks[alias] = {
                    "connection": target.connection,
                    "schema_fqn": target.schema_fqn,
                    "table_schema": target.table_schema,
                    "schema_children": child_schemas,
                    "get_schema_ok": (not schema_result.isError) and metadata_is_resolved(schema_payload),
                    "search_schema_ok": (not search_result.isError) and _search_has_results(search_payload),
                }
                _terminal_log(
                    f"{alias} verification: get_schema_ok={checks[alias]['get_schema_ok']}, "
                    f"search_schema_ok={checks[alias]['search_schema_ok']}, "
                    f"table_schema={target.table_schema or '(none)'}"
                )

            _terminal_log("CRAFT IDC/PANCANCER access verification finished")
            return {
                "hello": getattr(hello.content[0], "text", "") if hello.content else "",
                "candidates": candidates,
                "preview": preview_payload(payload),
                "targets": targets,
                "checks": checks,
            }


def _store_data_access_result(result: dict) -> None:
    for alias, target in result["targets"].items():
        if alias == "IDC":
            st.session_state["idc_connection_slug"] = target.connection
            st.session_state["idc_schema"] = target.schema
            st.session_state["idc_schema_fqn"] = target.schema_fqn
            st.session_state["idc_table_schema"] = target.table_schema
        elif alias == "PANCANCER_ATLAS_1":
            st.session_state["pancancer_connection_slug"] = target.connection
            st.session_state["pancancer_schema"] = target.schema
            st.session_state["pancancer_schema_fqn"] = target.schema_fqn
            st.session_state["pancancer_table_schema"] = target.table_schema
    st.session_state["connection_candidates"] = result["candidates"]
    st.session_state["connection_discovery_preview"] = result["preview"]
    st.session_state["data_access_checks"] = result["checks"]
    st.session_state["craft_hello"] = result["hello"]


def _data_access_ready() -> bool:
    checks = st.session_state.get("data_access_checks") or {}
    required = ("IDC", "PANCANCER_ATLAS_1")
    return all(
        checks.get(alias, {}).get("get_schema_ok") and checks.get(alias, {}).get("search_schema_ok")
        for alias in required
    )


def _search_has_results(payload) -> bool:
    if not isinstance(payload, dict):
        return False
    metadata = payload.get("list_metadata")
    if not isinstance(metadata, dict):
        return False
    results = metadata.get("results")
    return isinstance(results, list) and bool(results)


def _tool_result_payload(result):
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured
    text = "\n".join(getattr(item, "text", "") for item in getattr(result, "content", [])).strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        return text


def _check_llm_connection() -> str:
    _apply_llm_settings()
    _terminal_log(
        "Starting LLM tool-call test "
        f"provider={os.environ.get('LLM_PROVIDER')} model={os.environ.get('NEBIUS_MODEL')}"
    )
    client = make_client()
    resp = client.messages.create(
        model=getattr(client, "default_model", os.environ.get("NEBIUS_MODEL")),
        max_tokens=128,
        system="You are a tool-calling smoke test.",
        messages=[{"role": "user", "content": "Call add_numbers with a=2 and b=3."}],
        tools=[
            {
                "name": "add_numbers",
                "description": "Add two integers.",
                "input_schema": {
                    "type": "object",
                    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                    "required": ["a", "b"],
                },
            }
        ],
    )
    tool_uses = [block for block in resp.content if block.type == "tool_use"]
    if tool_uses:
        first = tool_uses[0]
        _terminal_log("LLM tool-call test returned a tool_use block")
        return f"Tool calling works: {first.name}({first.input})"
    text = "".join(block.text for block in resp.content if block.type == "text").strip()
    _terminal_log("LLM tool-call test returned text without tool_use")
    return f"Model responded without a tool call: {text[:180] or '(empty response)'}"


st.set_page_config(page_title="IDC / PanCancer Agent", layout="wide")
st.title("IDC / PanCancer Data Science Agent")
st.caption(
    "Explore cancer imaging, clinical, and molecular datasets with a schema-aware agent. "
    "The agent discovers tables first, asks CRAFT to generate SQL, executes queries, "
    "and writes an evidence-backed report."
)

if (
    config.TOKEN_CACHE_PATH.exists()
    and not st.session_state.get("data_access_checks")
    and not st.session_state.get("auto_data_access_check_attempted")
):
    st.session_state["auto_data_access_check_attempted"] = True
    with st.spinner("Checking IDC and PANCANCER data access"):
        try:
            _store_data_access_result(asyncio.run(_verify_biomedical_data_access()))
            st.rerun()
        except Exception as e:
            st.session_state["auto_data_access_error"] = str(e)


with st.sidebar:
    craft_tab, llm_tab, examples_tab = st.tabs(["CRAFT", "LLM", "Examples"])

    with craft_tab:
        st.header("CRAFT")
        st.text_input(
            "Project ID",
            value=_session_or_env("craft_project_id", "CRAFT_PROJECT_ID", config.PROJECT_ID),
            key="craft_project_id",
        )
        _apply_craft_settings()
        if st.button("Complete OAuth / Check IDC + PANCANCER", type="primary"):
            with st.spinner("Checking CRAFT OAuth and biomedical data access"):
                try:
                    _store_data_access_result(asyncio.run(_verify_biomedical_data_access()))
                    st.rerun()
                except Exception as e:
                    st.error(f"CRAFT/data access check failed: {e}")
        if _data_access_ready():
            st.success("CRAFT connected. IDC and PANCANCER data access verified.")
        elif st.session_state.get("data_access_checks"):
            st.error("CRAFT connected, but one or more dataset checks failed.")
        elif st.session_state.get("auto_data_access_error"):
            st.warning("Automatic data check did not complete. Use the button above to retry OAuth/check access.")
        else:
            st.info("Click once to complete OAuth and verify IDC/PANCANCER access.")

        checks = st.session_state.get("data_access_checks") or {}
        if checks:
            st.markdown(
                _markdown_table(
                    [
                        {
                            "dataset": alias,
                            "connection": item["connection"],
                            "scope": item["schema_fqn"],
                            "table_schema": item.get("table_schema") or "",
                            "ok": item["get_schema_ok"] and item["search_schema_ok"],
                        }
                        for alias, item in checks.items()
                    ],
                    ["dataset", "connection", "scope", "table_schema", "ok"],
                )
            )

        with st.expander("Advanced dataset settings"):
            st.text_input(
                "IDC database",
                value=_session_or_env("idc_database", "IDC_DATABASE", "IDC"),
                key="idc_database",
            )
            st.text_input(
                "IDC analysis scope name",
                value=_session_or_env("idc_schema", "IDC_SCHEMA", "IDC"),
                key="idc_schema",
            )
            st.text_input(
                "IDC schema FQN",
                value=_session_or_env(
                    "idc_schema_fqn",
                    "IDC_SCHEMA_FQN",
                    _default_scope_fqn(_default_idc_connection_slug(), "IDC"),
                ),
                key="idc_schema_fqn",
            )
            st.text_input(
                "IDC default table schema",
                value=_session_or_env("idc_table_schema", "IDC_TABLE_SCHEMA", ""),
                key="idc_table_schema",
                placeholder="Discovered automatically, e.g. IDC_V17",
            )
            st.text_input(
                "PANCANCER database",
                value=_session_or_env("pancancer_database", "PANCANCER_DATABASE", "PANCANCER_ATLAS_1"),
                key="pancancer_database",
            )
            st.text_input(
                "PANCANCER analysis scope name",
                value=_session_or_env("pancancer_schema", "PANCANCER_SCHEMA", "PANCANCER_ATLAS_1"),
                key="pancancer_schema",
            )
            st.text_input(
                "PANCANCER schema FQN",
                value=_session_or_env(
                    "pancancer_schema_fqn",
                    "PANCANCER_SCHEMA_FQN",
                    _default_scope_fqn(_default_pancancer_connection_slug(), "PANCANCER_ATLAS_1"),
                ),
                key="pancancer_schema_fqn",
            )
            st.text_input(
                "PANCANCER default table schema",
                value=_session_or_env("pancancer_table_schema", "PANCANCER_TABLE_SCHEMA", ""),
                key="pancancer_table_schema",
                placeholder="Discovered automatically, e.g. PANCANCER_ATLAS_FILTERED",
            )
            if st.session_state.get("connection_discovery_preview"):
                st.code(st.session_state["connection_discovery_preview"], language="json")
        if st.button("List MCP tools"):
            with st.spinner("Reading tool list"):
                try:
                    st.write(asyncio.run(_list_tools()))
                except Exception as e:
                    st.error(f"Tool discovery failed: {e}")

    with llm_tab:
        if "llm_provider_choice" not in st.session_state:
            st.session_state["llm_provider_choice"] = (
                "Anthropic" if _llm_provider() == "anthropic" else "Nebius Token Factory"
            )
        _ensure_session_default("nebius_model", "NEBIUS_MODEL")
        _ensure_session_default(
            "nebius_token_factory_url",
            "NEBIUS_TOKEN_FACTORY_URL",
            os.environ.get("TOKEN_FACTORY_URL", ""),
        )
        _ensure_session_default("nebius_token_factory_key", "NEBIUS_TOKEN_FACTORY_API_KEY")
        _ensure_session_default("nebius_api_base_url", "NEBIUS_API_BASE_URL")

        with st.form("llm_settings_form"):
            st.selectbox(
                "Provider",
                ["Nebius Token Factory", "Anthropic"],
                key="llm_provider_choice",
            )
            st.text_input(
                "NEBIUS_MODEL",
                key="nebius_model",
                placeholder="nvidia/nemotron-3-super-120b-a12b",
            )
            st.text_input(
                "Token Factory URL",
                key="nebius_token_factory_url",
                placeholder="https://api.tokenfactory.nebius.com/v1/",
            )
            st.text_input(
                "Token Factory key",
                key="nebius_token_factory_key",
                type="password",
            )
            st.text_input(
                "API base URL",
                key="nebius_api_base_url",
                placeholder="Optional",
            )
            saved_llm_settings = st.form_submit_button("Save LLM settings")
        _apply_llm_settings()
        if saved_llm_settings:
            st.toast("LLM settings saved.")
        for error in _llm_settings_errors():
            st.warning(error)
        if _has_llm_auth():
            st.success("LLM settings are ready.")
        else:
            st.info(_llm_auth_hint())
        if st.button("Test LLM"):
            with st.spinner("Testing LLM tool calls"):
                try:
                    st.success(_check_llm_connection())
                except Exception as e:
                    st.error(f"LLM test failed: {e}")

    with examples_tab:
        st.caption("Starter questions")
        for i, question in enumerate(EXAMPLE_QUESTIONS):
            if st.button(question, key=f"example_{i}"):
                st.session_state["question"] = question


targets = _build_targets()
target_rows = [
    {
        "dataset": target.alias,
        "connection": target.connection or "(missing)",
        "database": target.database,
        "scope_name": target.schema,
        "scope_fqn": target.schema_fqn or "(missing)",
        "table_schema": target.table_schema or "(auto)",
    }
    for target in targets.values()
]

left, right = st.columns([3, 2])
with left:
    question = st.text_area(
        "Analysis goal",
        value=st.session_state.get("question", DEFAULT_QUESTION),
        height=120,
    )
with right:
    st.subheader("Configured Targets")
    st.markdown(
        _markdown_table(
            target_rows,
            ["dataset", "connection", "database", "scope_name", "scope_fqn", "table_schema"],
        )
    )

if not _has_llm_auth():
    st.warning(_llm_auth_hint())

missing_settings = [row for row in target_rows if row["connection"] == "(missing)" or row["scope_fqn"] == "(missing)"]
data_ready = _data_access_ready()
if not data_ready:
    st.warning("Complete OAuth / Check IDC + PANCANCER in the sidebar before running the agent.")


if st.button("Run Agentic Analysis", type="primary", disabled=bool(missing_settings) or not data_ready or not _has_llm_auth()):
    trace_box = st.container()
    trace_box.subheader("Live Trace")
    status = trace_box.status("Investigating", expanded=True)
    output_base_dir = os.path.join("/tmp", "idc_pancancer_agent_runs")
    os.makedirs(output_base_dir, exist_ok=True)
    _terminal_log("Run Agentic Analysis clicked")
    _terminal_log(f"Question: {question}")
    _terminal_log(
        "Targets: "
        + json.dumps(
            {alias: target.__dict__ for alias, target in targets.items()},
            default=str,
        )
    )
    _terminal_log(f"Output base dir: {output_base_dir}")

    def on_event(kind: str, detail: str) -> None:
        _terminal_log(f"agent event {kind}: {detail}")
        if kind == "note":
            status.markdown(f"**Reasoning:** {detail}")
        elif kind == "tool":
            status.write(f"Tool: {detail}")
        else:
            status.write(detail)

    try:
        result = asyncio.run(
            run(
                question,
                targets=targets,
                on_event=on_event,
                output_base_dir=output_base_dir,
            )
        )
        status.update(label="Investigation complete", state="complete")
        st.session_state["idc_result"] = result
        _terminal_log(f"Run Agentic Analysis completed. Output dir: {result.out_dir}")
    except BaseException as e:
        _terminal_log(f"Run Agentic Analysis failed: {type(e).__name__}: {e}")
        traceback.print_exc()
        status.update(label="Investigation failed", state="error")
        st.exception(e)


result = st.session_state.get("idc_result")
if result is not None:
    st.divider()
    report_col, chart_col = st.columns([3, 2])
    with report_col:
        st.subheader("Report")
        st.markdown(result.report)
    with chart_col:
        for path in result.chart_paths:
            st.image(path, width="stretch")

    with st.expander(f"Reasoning Trace ({len(result.notes)} notes)"):
        for i, note in enumerate(result.notes, 1):
            st.markdown(f"{i}. {note}")

    with st.expander(f"Generated SQL ({len(result.sql_log)} queries)"):
        for dataset, label, sql in result.sql_log:
            st.markdown(f"**{dataset}: {label}**")
            st.code(sql, language="sql")

    with st.expander(f"Collected Result Sets ({len(result.collected)})"):
        for item in result.collected:
            st.markdown(f"**{item.get('dataset')}: {item.get('question')}**")
            st.json(item)

    st.caption(f"Outputs saved to `{result.out_dir}`")
