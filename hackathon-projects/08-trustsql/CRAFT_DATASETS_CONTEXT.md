# CRAFT Datasets & Dashboard Planning Context

> Exported context from Cursor chat — Emergence Hackathon project  
> Date: July 11, 2026

---

## Table of Contents

1. [What is CRAFT?](#what-is-craft)
2. [Project MCP Configuration](#project-mcp-configuration)
3. [Available Data Connections & Databases](#available-data-connections--databases)
4. [CRAFT MCP Tools](#craft-mcp-tools)
5. [Dashboard Strategy: Combining Datasets](#dashboard-strategy-combining-datasets)
6. [Recommended Single Dataset: DEPS_DEV_V1](#recommended-single-dataset-deps_dev_v1)
7. [Runner-Up: BRAZILIAN_E_COMMERCE](#runner-up-brazilian_e_commerce)
8. [Architecture Sketch](#architecture-sketch)
9. [Quick Decision Matrix](#quick-decision-matrix)
10. [Suggested Build Plan](#suggested-build-plan)

---

## What is CRAFT?

**CRAFT** (by **Emergence AI**) is an enterprise data automation platform that connects AI tools (like Cursor) to governed data sources through the **Model Context Protocol (MCP)**.

> **Note:** This is **not** the separate [Craft.do](https://craft.do) note-taking app (which also has MCP, but for documents).

### What it does

CRAFT acts as a **governed data layer** for AI assistants. Instead of guessing schema or writing ad-hoc SQL, you can:

- Discover what data exists (connections, databases, schemas, tables)
- Translate questions into SQL (`generate_sql`)
- Run read-only queries (`execute_query`)
- Resolve business terms like "ARR" or "churn rate" (`resolve_term`)
- Build charts from results (`generate_plotly_chart`)

### Key properties

| Property | Value |
|----------|-------|
| Platform | Emergence AI CRAFT |
| Protocol | Model Context Protocol (MCP) |
| Auth | OAuth 2.0 PKCE (Google/Microsoft sign-in) |
| Data backend | Snowflake data connections |
| Governance | Per-project tool allowlist, audit logging, read-only SELECT only |
| Official docs | https://docs.emergence.ai/platform/mcp-server |

CRAFT is Emergence AI's platform for **machine-scale data automation** — it lets AI agents query and analyze enterprise data safely, with governance, audit logging, and read-only access.

---

## Project MCP Configuration

Configured in `mcp.json.example` (copy to `mcp.json` locally — do not commit):

```json
{
  "mcpServers": {
    "Craft": {
      "type": "http",
      "url": "https://nebius.emergence.ai/mcp",
      "headers": {
        "X-Project-ID": "your-project-id-here"
      },
      "auth": {
        "CLIENT_ID": "em-runtime-mcp",
        "scopes": ["openid", "profile", "email", "organization"]
      }
    }
  }
}
```

- **Endpoint:** Nebius-hosted Emergence deployment (`nebius.emergence.ai`)
- **Project ID:** `your-project-id-here`
- **Auth:** OAuth via Keycloak (`em-runtime-mcp` client)

---

## Available Data Connections & Databases

There are **9 active Snowflake data connections**, each with one database.

### Summary Table

| Connection Slug | Database | Domain |
|---------------|----------|--------|
| `brazilian-e-commerce-YOUR_PROJECT_SUFFIX` | BRAZILIAN_E_COMMERCE | Olist Brazilian e-commerce marketplace |
| `crypto-YOUR_PROJECT_SUFFIX` | CRYPTO | Blockchain (Bitcoin, Ethereum, Zilliqa) |
| `deps-dev-v1-YOUR_PROJECT_SUFFIX` | DEPS_DEV_V1 | Software dependencies & security advisories |
| `firebase-YOUR_PROJECT_SUFFIX` | FIREBASE | Mobile app analytics events (Firebase) |
| `ga4-YOUR_PROJECT_SUFFIX` | GA4 | Google Analytics 4 e-commerce |
| `github-repos-YOUR_PROJECT_SUFFIX` | GITHUB_REPOS | GitHub repository metadata |
| `idc-YOUR_PROJECT_SUFFIX` | IDC | Medical imaging / cancer research (DICOM, TCGA) |
| `pancancer-atlas-1-YOUR_PROJECT_SUFFIX` | PANCANCER_ATLAS_1 | Genomic & clinical cancer data |
| `thelook-ecommerce-YOUR_PROJECT_SUFFIX` | THELOOK_ECOMMERCE | Retail e-commerce analytics |

---

### 1. BRAZILIAN_E_COMMERCE

- **FQN:** `brazilian-e-commerce-YOUR_PROJECT_SUFFIX.BRAZILIAN_E_COMMERCE`
- **Description:** Olist Brazilian e-commerce marketplace as a star-like operational analytics layer centered on `OLIST_ORDERS`, with related fact tables for line items (`OLIST_ORDER_ITEMS`), payments (`OLIST_ORDER_PAYMENTS`), and reviews (`OLIST_ORDER_REVIEWS`), plus dimension/reference tables for customers, sellers, products, geolocation, and category translation.
- **Key join paths:** Orders → customers via `customer_id`; order items → products/sellers via `product_id`/`seller_id`; postal codes → geolocation via `*_zip_code_prefix`.
- **Use cases:** Funnel analysis, fulfillment, logistics, customer satisfaction.

---

### 2. CRYPTO

- **FQN:** `crypto-YOUR_PROJECT_SUFFIX.CRYPTO`
- **Description:** Comprehensive blockchain data across Bitcoin, Ethereum, and Zilliqa. Schemas include CRYPTO_BAND, CRYPTO_BITCOIN, CRYPTO_ETHEREUM with blocks, transactions, and logs.
- **Key tables:** `BLOCKS`, `TRANSACTIONS`, `LOGS`
- **Key identifiers:** `block_height`, `transaction_hash`
- **Use cases:** Temporal analysis, transaction tracking.

---

### 3. DEPS_DEV_V1 ⭐ Recommended

- **FQN:** `deps-dev-v1-YOUR_PROJECT_SUFFIX.DEPS_DEV_V1`
- **Description:** Software dependencies and security advisories. Tracks package versions, dependencies, and related metadata across systems like MAVEN and NPM.
- **Key tables:** `ADVISORIES` (security advisories with severity, disclosure timestamps), `DEPENDENCIES` (package dependency graphs)
- **Temporal model:** `SnapshotAt` timestamps for historical state tracking
- **Use cases:** Vulnerability prioritization, dependency risk, patch planning.

---

### 4. FIREBASE

- **FQN:** `firebase-YOUR_PROJECT_SUFFIX.FIREBASE`
- **Description:** User interaction events from a mobile application using Firebase analytics. Partitioned tables by date range.
- **Key tables:** `EVENTS` (user interactions, timestamps, event types, user identifiers), `AUG` (August events subset)
- **Key identifiers:** `user_pseudo_id`
- **Use cases:** User behavior analysis, app performance over time.

---

### 5. GA4

- **FQN:** `ga4-YOUR_PROJECT_SUFFIX.GA4`
- **Description:** Google Analytics 4 e-commerce user interactions and behaviors.
- **Key schema:** `GA4_OBFUSCATED_SAMPLE_ECOMMERCE`
- **Key tables:** `DEC_2020_SESSIONS`, `DEC_ENGAGED_SESSIONS`, date-partitioned `EVENTS` tables, `PURCHASED_USERS_NOV`
- **Use cases:** Engagement analysis, conversion metrics, purchase tracking.

---

### 6. GITHUB_REPOS

- **FQN:** `github-repos-YOUR_PROJECT_SUFFIX.GITHUB_REPOS`
- **Description:** GitHub repository insights — programming languages, licenses, commits, file contents, and metadata.
- **Key tables:** `LANGUAGES`, `LICENSES`, `SAMPLE_COMMITS`, `SAMPLE_CONTENTS`, `SAMPLE_FILES`, `SAMPLE_REPOS`
- **Key identifier:** `repo_name` (primary key across tables)
- **Use cases:** Language distribution, commit history, repository usage patterns.

---

### 7. IDC (Imaging Data Commons)

- **FQN:** `idc-YOUR_PROJECT_SUFFIX.IDC`
- **Description:** Imaging analysis and cancer research. Integrates imaging and clinical metadata.
- **Key schema:** `IDC_V17`
- **Key tables:** `ANALYSIS_RESULTS_METADATA`, `AUXILIARY_METADATA`, `TCGA_CLINICAL_REL9`, `DICOM_ALL`, `VERSION_METADATA`
- **Use cases:** Imaging analysis, clinical correlation, cancer research.

---

### 8. PANCANCER_ATLAS_1

- **FQN:** `pancancer-atlas-1-YOUR_PROJECT_SUFFIX.PANCANCER_ATLAS_1`
- **Description:** Genomic and clinical data from the PanCancer Atlas project across various cancer types.
- **Key schema:** `PANCANCER_ATLAS_FILTERED`
- **Key tables:** `ALL_CNVR_DATA_BY_GENE_FILTERED`, `CLINICAL_PANCAN_PATIENT_WITH_FOLLOWUP_FILTERED`, `MC3_MAF_V5_ONE_PER_TUMOR_SAMPLE`
- **Key identifiers:** Participant and sample barcodes
- **Use cases:** Cross-study genomic analysis, mutation annotations, survival analysis.

---

### 9. THELOOK_ECOMMERCE

- **FQN:** `thelook-ecommerce-YOUR_PROJECT_SUFFIX.THELOOK_ECOMMERCE`
- **Description:** Retail e-commerce funnel from customer profiles and product catalog through inventory, orders, order items, and site events.
- **Key tables:** `USERS`, `PRODUCTS`, `DISTRIBUTION_CENTERS`, `ORDERS`, `ORDER_ITEMS`, `EVENTS`, `INVENTORY_ITEMS`
- **Timestamp anchors:** `created_at`, `shipped_at`, `delivered_at`, `returned_at`, `sold_at`
- **Use cases:** Behavioral/session analysis, sales performance, merchandising, inventory.

---

## CRAFT MCP Tools

### Catalog tools (always available)

| Tool | Purpose |
|------|---------|
| `hello_world` | Sanity check — no auth required |
| `list_data_connections` | List available connections with slugs |
| `list_databases` | List databases under a connection |
| `get_schema` | Get metadata for database/schema/table |
| `search_schema` | Text search across catalog metadata |

### Talk2Data tools (query & analysis)

| Tool | Purpose |
|------|---------|
| `generate_sql` | Natural language → SQL (required before `execute_query` for NL questions) |
| `execute_query` | Run read-only SELECT queries (max 500 rows) |
| `get_result_page` | Paginate truncated query results |
| `resolve_term` | Resolve business terms (e.g., "ARR", "churn rate") |
| `sample_data` | Preview up to 100 rows from a table |
| `generate_plotly_chart` | Create Plotly charts from tabular data |

### Constraints

- `execute_query` accepts **SELECT only** — no DDL/DML
- `generate_sql` first call may take 3–8s (cold start)
- All tools except `hello_world` require `X-Project-ID` header
- Per-project tool allowlist enforced server-side

---

## Dashboard Strategy: Combining Datasets

### Key insight

The 9 datasets sit in **different domains** with no shared customer ID or universal join key. **High impact comes from going deep in one decision domain** and enriching with external data — not from force-joining all 9.

For a hackathon, pick **one primary storyline** and optionally add a **second dataset as supporting signal**.

---

### Top 3 high-impact dashboard concepts (multi-dataset)

#### 1. Supply Chain Risk & Open-Source Security Command Center

- **Primary:** `DEPS_DEV_V1` + `GITHUB_REPOS`
- **Audience:** CISO, engineering leadership, platform teams
- **External data:** NVD/CVE, OSV, EPSS, CISA KEV, GitHub API, OpenSSF Scorecard
- **Decisions:** Patch priority, license risk, remediation velocity

#### 2. Unified Commerce Growth & Fulfillment Decision Hub

- **Primary:** `THELOOK_ECOMMERCE` or `BRAZILIAN_E_COMMERCE`
- **Supporting:** `GA4` + `FIREBASE` (as behavioral pattern templates)
- **External data:** Google Trends, Open-Meteo weather, FRED macro, competitor pricing
- **Decisions:** Promo timing, inventory bets, funnel optimization, logistics SLA

#### 3. Precision Oncology Research & Trial Matching Dashboard

- **Primary:** `PANCANCER_ATLAS_1` + `IDC`
- **Audience:** Research ops, biotech, clinical decision support
- **External data:** ClinVar, COSMIC, ClinicalTrials.gov, ChEMBL, DrugBank
- **Decisions:** Trial eligibility, biomarker discovery, imaging ↔ molecular correlation

---

### Hackathon "dual-tab" concept (if combining two domains)

**"DecisionOS — Supply Chain & Revenue Risk"**

| Tab | Data | External enrichments | Decisions |
|-----|------|---------------------|-----------|
| Tab A: Code Risk | DEPS_DEV_V1 + GITHUB_REPOS | NVD/CVE + EPSS | Patch priority, license risk |
| Tab B: Commerce Risk | THELOOK_ECOMMERCE | Google Trends + price index | Promo timing, inventory bets |

Shared layer: reusable "risk score" model (severity × exposure × trend).

---

## Recommended Single Dataset: DEPS_DEV_V1

**Pick `DEPS_DEV_V1`** when the main constraint is **free or very cheap external data that's easy to wire up**.

### Why this one

| Criterion | DEPS_DEV_V1 |
|-----------|-------------|
| Free external APIs | Excellent — many security feeds are public |
| Join keys | CVE IDs, package names, ecosystems (npm, maven, etc.) |
| Time to integrate | Hours, not days |
| Decision value | Clear actions: patch, upgrade, block, accept risk |
| Audience | Engineering leads, security, platform teams |

### Why other datasets rank lower for this criterion

| Dataset | Issue |
|---------|-------|
| E-commerce (TheLook, Brazilian, GA4, Firebase) | Trends/weather work, but sharp dashboards often need paid ad/CRM data |
| GITHUB_REPOS | Useful, but better as a *second* dataset paired with DEPS |
| CRYPTO | Free price feeds exist, but decision story is narrower (trading/risk) |
| IDC / PanCancer | Rich science story, but external clinical APIs are heavier and specialized |

---

### Free external sources to plug in

| External source | Cost | What it adds | How it joins |
|-----------------|------|--------------|--------------|
| [NVD API 2.0](https://nvd.nist.gov/developers/vulnerabilities) | Free | CVSS score, description, CWE | `CVE-XXXX-XXXX` from advisories |
| [EPSS](https://www.first.org/epss/) | Free (daily CSV) | Exploit probability (0–1) | CVE ID |
| [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | Free JSON | "Actively exploited in the wild" flag | CVE ID |
| [OSV.dev API](https://osv.dev/) | Free | Affected package versions | Package name + version |
| [GitHub Advisory DB](https://github.com/advisories) | Free | Extra advisory metadata | GHSA/CVE crosswalk |

No paid API keys required for a solid v1.

---

### Dashboard: Vulnerability Prioritization Command Center

**Core question:** *What should we fix this week?*

#### Panels

1. **Priority queue** — rank advisories by: `CVSS × EPSS × KEV_flag × dependency_fanout`
2. **Blast radius** — how many packages depend on each vulnerable library
3. **Ecosystem breakdown** — npm vs maven vs pip exposure
4. **Remediation tracker** — open vs patched over time (using `SnapshotAt` temporal data)
5. **"Exploit window"** — advisories with high EPSS but not yet patched

#### Example decisions

- Patch these 10 CVEs first (exploited + high downstream impact)
- Block new installs of package X until version Y
- Accept risk on low-EPSS dev-only dependencies

---

## Runner-Up: BRAZILIAN_E_COMMERCE

If the audience is **business/ops** rather than engineering:

| External source | Cost | What it adds | How it joins |
|-----------------|------|--------------|--------------|
| Google Trends (`pytrends`) | Free | Demand signals by category | Date + product category |
| Open-Meteo | Free | Weather vs shipping delays | Date + region (geolocation) |
| FRED / World Bank | Free | Brazil macro context | Date |

**Trade-off:** External joins are looser (date/region/category) and decisions are less crisp than "patch CVE-2024-XXXX today."

---

## Architecture Sketch

```mermaid
flowchart LR
    subgraph internal [CRAFT Snowflake]
        DEPS[DEPS_DEV_V1]
        GH[GITHUB_REPOS]
        TL[THELOOK_ECOMMERCE]
        BR[BRAZILIAN_E_COMMERCE]
    end

    subgraph external [External APIs]
        NVD[NVD / EPSS]
        TRENDS[Google Trends]
        TRIALS[ClinicalTrials.gov]
    end

    subgraph craft [CRAFT MCP in Cursor]
        SQL[generate_sql + execute_query]
        CHART[generate_plotly_chart]
    end

    subgraph dash [Decision Dashboard]
        SCORE[Risk Scoring Layer]
        UI[Plotly / Streamlit / React]
    end

    DEPS --> SQL
    GH --> SQL
    TL --> SQL
    NVD --> SCORE
    TRENDS --> SCORE
    SQL --> SCORE
    SCORE --> CHART
    CHART --> UI
```

Use CRAFT for discovery and SQL; cache external API pulls locally; render with Plotly via CRAFT or a thin Streamlit/React front end.

---

## Quick Decision Matrix

| If your audience is… | Build this |
|----------------------|------------|
| Tech / security / platform | DEPS_DEV_V1 + GITHUB_REPOS + CVE/EPSS |
| Business / growth / ops | THELOOK or BRAZILIAN_E_COMMERCE + trends/weather |
| Healthcare / research | PANCANCER_ATLAS + IDC + ClinicalTrials.gov |
| "Wow factor" / general | Commerce dashboard with live external signals |

---

## Suggested Build Plan

### For DEPS_DEV_V1 dashboard (1–2 days)

1. Explore `ADVISORIES` + `DEPENDENCIES` in CRAFT (`get_schema`, `sample_data`)
2. Pull EPSS + CISA KEV once and cache locally (CSV/JSON)
3. Enrich top CVEs via NVD API
4. Build scoring model: `priority = CVSS × EPSS × KEV_flag × fanout`
5. Chart with CRAFT's `generate_plotly_chart` or export to Streamlit/React

### CRAFT workflow for queries

```
1. list_data_connections  → get connection slug
2. list_databases         → get database FQN
3. get_schema             → explore tables/columns
4. generate_sql           → NL question → SQL (do not hand-write SQL)
5. execute_query          → run SELECT
6. generate_plotly_chart  → visualize results
```

---

## External Data Sources Reference (All Options)

| Source | Use case | Access |
|--------|----------|--------|
| NVD / OSV / EPSS | Vulnerability prioritization | Free APIs |
| CISA KEV | Known exploited vulns | Free JSON |
| Google Trends | Demand forecasting (e-commerce) | Free (`pytrends`) |
| Open-Meteo / NOAA | Weather-driven demand | Free API |
| FRED / World Bank | Macro context | Free APIs |
| ClinicalTrials.gov | Oncology trial matching | Free API |
| OpenStreetMap / geocoding | Regional fulfillment analysis | Free |
| CoinGecko | Crypto price enrichment | Free tier |
| GitHub API | Repo metadata enrichment | Free tier |

---

## References

- [Emergence AI MCP Server Docs](https://docs.emergence.ai/platform/mcp-server)
- [Emergence AI Data Connections](https://docs.emergence.ai/platform/data-connections)
- [MCP: Connect External Applications to CRAFT](https://docs.emergence.ai/mcp-docs)
- [NVD API 2.0](https://nvd.nist.gov/developers/vulnerabilities)
- [EPSS Scores](https://www.first.org/epss/)
- [CISA KEV Catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog)
- [OSV.dev](https://osv.dev/)
