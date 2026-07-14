# ClearPath — verified trade-compliance agent

## Current task
**Task 2 of 3: the UI.** A single-screen Next.js app (dark mission-control) that CALLS the
backend — it does not reimplement any logic. A thin FastAPI layer (`backend/server.py`) wraps
`orchestrator.run()` and streams the audit events over SSE so the feed reveals one line at a
time. Backend spine (task 1) lives under `backend/`; the UI is `src/app/` at the repo root.

### Run the UI (two processes)
```
# 1) API (from backend/)
cd backend && ./.venv/bin/python -m uvicorn server:app --port 8000
# 2) UI (from repo root) — bypass pnpm's build-approval gate by calling next directly
./node_modules/.bin/next dev            # http://localhost:3000
```
The UI reads `NEXT_PUBLIC_API_BASE` (default `http://127.0.0.1:8000`). FastAPI has CORS open
for dev. Endpoints: `GET /demo-products`, `GET /corpus`, `POST /run` (text/event-stream).

## Task 1 (done): the backend spine, verified in the terminal.
No Postgres/pgvector, no RAG retrieval, no Docker. Lean and correct. `run_demo.py` passes all
three cases; screening is now the LIVE trade.gov CSL API.

## HARD INVARIANT (do not violate)
1. **`engines/` must NOT import any openai/LLM code.** Everything under `backend/engines/`
   (`dg_tree.py`, `duty_calc.py`, `screening.py`, `policy_gate.py`) is pure, deterministic
   Python. LLM code lives ONLY in `backend/nebius_client.py` and `backend/agents/`.
2. **The policy gate's verdict is FINAL. No LLM may override it.** `engines/policy_gate.py`
   evaluates hard rules in order and its `Verdict` is authoritative.

There is a guard test for invariant #1 — see the import check in `run_demo` / the note below;
`engines/` importing `openai`, `nebius_client`, or `agents` is a build-breaking error.

## Layout
```
backend/
  models.py            # pydantic data contract (pydantic only — engine-safe)
  pinned_corpus.py     # honest RAG stand-in: pinned regulation text, labelled by source
  nebius_client.py     # OpenAI-SDK wrapper -> Nebius, records per-call telemetry
  agents/              # LLM agents (planner=Llama, classifier=Qwen, verifier=DeepSeek)
  engines/             # pure deterministic logic — NO LLM imports
  orchestrator.py      # planner -> classifier -> (dg+duty+screening) -> verifier -> policy_gate
  check_connectivity.py# STEP 0: ping all 3 models
  run_demo.py          # acceptance harness (3 cases: approve / block / escalate)
  data/demo_products.json
```

## Run
```
cd backend
cp .env.example .env      # then paste NEBIUS_API_KEY
.venv/bin/python check_connectivity.py   # STEP 0 — stop if this fails
.venv/bin/python run_demo.py             # acceptance: all 3 cases must pass
```

## Models (Nebius Token Factory, base_url https://api.tokenfactory.nebius.com/v1/)
- planner  = `meta-llama/Llama-3.3-70B-Instruct`
- classifier = `Qwen/Qwen2.5-72B-Instruct`
- verifier = `deepseek-ai/DeepSeek-V3`

## Policy rules (evaluated in order, first match wins)
- HARD-02: standalone_cells + air + soc>30% -> BLOCK (PI965 30% SOC air limit)
- HARD-03: screening hit -> ESCALATE_TO_HUMAN
- HARD-04: classification confidence < 0.80 -> ESCALATE_TO_HUMAN
- HARD-05: any unsupported verifier citation -> ESCALATE_TO_HUMAN
- default -> APPROVE
