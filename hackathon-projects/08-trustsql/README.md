# TrustSQL

**AI Agent for SQL Output Verification** — Emergence AI + Nebius Token Factory Hackathon

TrustSQL verifies whether the **result** of a SQL query can be trusted. A query may execute successfully but still produce wrong business insights due to bad joins, missing filters, wrong aggregations, and more.

## Stack

| Layer | Platform |
|-------|----------|
| Data | **CRAFT MCP** via [`mcp.json.example`](mcp.json.example) |
| LLM | **Nebius Token Factory** |
| UI | **Streamlit** |

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Configure environment (never commit .env or mcp.json)
cp .env.example .env
cp mcp.json.example mcp.json
# Set NEBIUS_API_KEY, CRAFT_PROJECT_ID, and CRAFT_PROJECT_SUFFIX in .env
# Connection slugs use the first 8 characters of your project ID as the suffix

# Run
streamlit run streamlit_app.py
```

## Environment Variables

```bash
NEBIUS_API_KEY=...              # Nebius Token Factory
NEBIUS_MODEL=meta-llama/Meta-Llama-3.1-70B-Instruct
CRAFT_PROJECT_ID=...            # Emergence project UUID (also in mcp.json)
CRAFT_PROJECT_SUFFIX=...        # First 8 chars of project ID (connection slug suffix)
CRAFT_ACCESS_TOKEN=...          # Optional — sidebar OAuth sign-in is preferred
TRUSTSQL_OFFLINE_MODE=false     # Use DuckDB fallback when true
```

## CRAFT MCP (Live Snowflake)

**You do not need a separate access token** if CRAFT MCP already works in Cursor. Streamlit uses the same OAuth flow:

1. Open the app at **http://127.0.0.1:8501** (not `localhost`)
2. In the sidebar, click **Sign in with CRAFT**
3. Sign in with the same Google/Microsoft account you use in Cursor
4. After redirect back to `http://127.0.0.1:8501`, click **Test CRAFT Connection**
5. Uncheck **Offline mode**, then run verification

Optional: paste a bearer token under **Advanced** or set `CRAFT_ACCESS_TOKEN` in `.env`.

**Note:** Real THELOOK schema uses `order_id` (not `id`), microsecond epoch timestamps, and quoted lowercase column names in Snowflake.

## Agent Pipeline

1. Resolve business terms via CRAFT MCP (`resolve_term`)
2. Extract business intent (Nebius LLM)
3. Parse SQL structure (`sqlglot`)
4. Compare SQL vs intent
5. Generate verification hypotheses
6. Execute validation SQL via CRAFT MCP (`execute_query`)
7. Reason over evidence (Nebius LLM)
8. Compute weighted confidence score (includes **Policy Verification**)
9. Generate report + corrected SQL

### SQL input modes

- **Paste your own SQL** — verify analyst-written queries
- **Generate with CRAFT** — calls CRAFT `generate_sql`, then verifies the result

### Company policies (SOC 2)

[`config/data_policies.yaml`](config/data_policies.yaml) implements a **SOC 2 Type II**-aligned policy pack mapped to Trust Service Criteria:

| TSC | Policies |
|-----|----------|
| **CC6.1** Security | Read-only SQL, no admin functions, no secrets in queries |
| **C1.1** Confidentiality | No `SELECT *` on PII, sensitive column warnings |
| **P3.1** Privacy | Data minimization on USERS exports |
| **PI1.1–PI1.2** Processing integrity | Completed-order revenue filters, anti double-count |
| **A1.2** Availability | Date bounds / LIMIT on large fact tables |
| **CC7.2** Monitoring | Bulk-export pattern detection |

The **Policy Verification** card evaluates every query against this file. Replace `org_name` and rules with your auditor-approved control set.

## Demo

Click **Example Dataset** in the sidebar to load a flawed THELOOK_ECOMMERCE query, then **Run Verification**.

## Project Structure

```
streamlit_app.py      # Entry point
agents/               # Multi-phase verification pipeline
tools/mcp/            # CRAFT MCP client (reads mcp.json)
tools/adapters/       # CRAFT MCP + DuckDB adapters
models/               # Dataclasses
ui/                   # Streamlit components
config/               # Settings, weights, connections
sample_data/          # Demo examples
```
