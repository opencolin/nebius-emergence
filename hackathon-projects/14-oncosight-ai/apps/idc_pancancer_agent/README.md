# IDC / PanCancer Data Science Agent

This app is an agentic biomedical data science demo over CRAFT datasets such as `IDC`
and `PANCANCER_ATLAS_1`.

The agent does not write SQL directly. It discovers schema, asks CRAFT `generate_sql`
plain-English analytical questions, executes the generated SQL, pages results back, builds
charts, and writes an auditable report.

The demo now uses the CRAFT pattern that works against the live Nebius cluster:

- IDC Text2SQL scope: `idc-<project-prefix>.IDC`
- PanCancer Text2SQL scope: `pancancer-atlas-1-<project-prefix>.PANCANCER_ATLAS_1`
- Discovered table schemas are stored separately for samples, for example `IDC_V17` and
  `PANCANCER_ATLAS_FILTERED`.

## Run

From the repository root:

```bash
.venv/bin/pip install -r apps/idc_pancancer_agent/requirements.txt
.venv/bin/streamlit run apps/idc_pancancer_agent/app.py
```

In the sidebar:

1. Click **Complete OAuth / Check IDC + PANCANCER** once. The app completes CRAFT OAuth,
   discovers the IDC and PANCANCER data connections, verifies database-level schema access,
   and records the discovered table schemas.
2. Enter the Nebius model, Token Factory URL, and Token Factory key in the LLM tab.
3. Use **Test LLM**.
4. Run one of the starter questions.

After OAuth is cached, the app automatically re-checks IDC and PANCANCER data access on
page load. You do not need to enter connection slugs for the normal demo flow.

## Live Smoke Test

The rebuilt target model was smoke-tested against CRAFT with:

```text
IDC connection: idc-1f7e14d8
scope FQN: idc-1f7e14d8.IDC
generated SQL table: "IDC"."IDC_V17"."ORIGINAL_COLLECTIONS_METADATA"
result: 142 imaging collections
```

## Architecture

```text
Streamlit UI
  -> agent.run()
  -> LLM tool-use loop
  -> ToolExecutor
  -> CRAFT MCP tools
       search_schema
       get_schema
       sample_data
       generate_sql
       execute_query
       get_result_page
       generate_plotly_chart
```

## Output

Each run writes to:

```text
apps/idc_pancancer_agent/runs/investigation_<timestamp>/
```

Files:

- `report.md`
- `dataset_targets.json`
- `reasoning_trace.md`
- `sql_queries.txt`
- `raw_data.json`
- `chart_*.png`

## Design Notes

- `generate_sql` is dataset-scoped. IDC and PANCANCER use separate CRAFT data connections.
  For cross-dataset analysis, the agent should query
  each dataset separately first.
- The prompt requires schema discovery before claims.
- Cross-dataset linkage is treated as uncertain until identifiers are verified.
- Reports are exploratory research support, not clinical advice.
