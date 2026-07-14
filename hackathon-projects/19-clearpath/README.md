# ClearPath — verified trade-compliance agent

**Can this shipment legally cross the border, and which carriers will carry it?**
ClearPath answers that for goods with lithium inside — classification, dangerous-goods,
duty/landed-cost, and restricted-party screening — and every answer is **cited, verified,
and sealed behind a deterministic policy gate no language model can override.**

The register is an engineering document, because that's what a compliance record is: the
audit trail is the product, and the verdict is just its last line.

---

## The guarantee

LLMs are fast and fluent — and occasionally, confidently wrong. In a compliance product
that's fatal. So ClearPath lets models do the *reasoning* and pure, deterministic Python do
the *deciding*:

- **Three models reason** — a planner (Llama-3.3-70B), a classifier (Qwen2.5-72B), and a
  verifier (DeepSeek-V3), each with a narrow job.
- **Four engines compute and enforce** — dangerous-goods, duty, screening, and the policy
  gate are plain Python: testable, reproducible, no model in the loop.
- **The policy gate has the final word.** Its verdict is authoritative; nothing downstream
  can talk around it.

Every run streams its reasoning line by line and lands in a **tamper-evident hash-chained
audit log**, so you can show a regulator *why* a decision was made — the record, not a
recollection.

### Hard invariants (do not violate)

1. **`backend/engines/` must not import any LLM/OpenAI code.** Everything under `engines/`
   (`dg_tree.py`, `duty_calc.py`, `screening.py`, `policy_gate.py`) is pure, deterministic
   Python. LLM code lives only in `backend/nebius_client.py` and `backend/agents/`.
2. **The policy gate's verdict is final.** `engines/policy_gate.py` evaluates hard rules in
   order (first match wins); its `Verdict` is authoritative and no LLM may override it.

Policy rules, evaluated in order:

| Rule | Condition | Verdict |
|------|-----------|---------|
| HARD-02 | standalone cells + air + SoC > 30% (PI965 30% air limit) | **BLOCK** |
| HARD-03 | restricted-party screening hit | **ESCALATE** |
| HARD-04 | classification confidence < 0.80 | **ESCALATE** |
| HARD-05 | any unsupported verifier citation | **ESCALATE** |
| default | — | **APPROVE** |

---

## Architecture

A monorepo: a **Next.js** app at the repo root that *calls* a thin **FastAPI** layer, which
wraps the pipeline and streams the audit events over Server-Sent Events.

```
Browser (Next.js, App Router)
   │  /api/* ── Next rewrite ──▶ FastAPI (backend/server.py)
   │                                   │  POST /run  (text/event-stream)
   ▼                                   ▼
 live audit feed  ◀── SSE ──  orchestrator.run():
                              planner → classifier → (dg_tree + duty_calc + screening)
                                       → verifier → policy_gate (FINAL)
                                   │
                                   ├─▶ Neon Postgres  (per-user checks: dashboard + history)
                                   └─▶ audit_chain    (tamper-evident hash chain)
```

- **Auth** is [Clerk](https://clerk.com). Every compliance check is saved scoped to the
  signed-in Clerk user; the FastAPI layer verifies the session JWT server-side (JWKS) and
  trusts only its `sub`. With no Clerk keys the app runs in a **dev-mode fallback** so the
  core features stay runnable.
- **Screening** is live against the U.S. government [Consolidated Screening List](https://www.trade.gov/consolidated-screening-list) (trade.gov CSL).
- **Design** is the "Industry" direction — a light blueprint / engineering-document theme
  (steel-blue accent, Barlow Condensed × Barlow, IBM Plex Mono for readouts; the landing
  adds Instrument Serif). See `src/app/globals.css` for the token system.

---

## Repository layout

```
.
├─ src/app/                     Next.js App Router
│  ├─ (marketing)/page.tsx      public landing ("The Instrument")
│  ├─ (app)/app/                authenticated product (shared shell + Clerk)
│  │  ├─ dashboard/  check/  feasibility/  history/  settings/
│  │  └─ history/[id]/          re-opens a sealed check from the audit log
│  ├─ layout.tsx  globals.css   fonts + the design-token system
│  └─ sign-in/  sign-up/        Clerk auth pages
├─ src/components/              intake, app-shell, history-controls, logo, …
├─ src/lib/                     auth, checks (server reads), actions (save), types
├─ src/middleware.ts            Clerk route protection for /app/*
├─ next.config.ts               /api/* → BACKEND_ORIGIN rewrite (SSE-safe)
│
└─ backend/                     FastAPI + the pipeline
   ├─ server.py                 SSE /run, /checks (per-user), /feasibility, /ingest-msds …
   ├─ orchestrator.py           planner → classifier → engines → verifier → gate
   ├─ agents/                   LLM agents (planner / classifier / verifier)
   ├─ engines/                  pure deterministic logic — NO LLM imports
   ├─ nebius_client.py          OpenAI-SDK wrapper → Nebius Token Factory
   ├─ auth.py  checks_db.py     Clerk JWT verification + Neon per-user store
   ├─ models.py  pinned_corpus.py  audit_chain.py
   └─ run_demo.py               acceptance harness (approve / block / escalate)
```

---

## Local development

**Prerequisites:** Node 20+, Python 3.11+, a Nebius Token Factory key, a Neon Postgres URL,
and (optional) Clerk keys.

### 1. Backend (FastAPI, port 8000)

```bash
cd backend
python -m venv .venv && ./.venv/bin/pip install -e .   # or: uv sync
cp .env.example .env            # then fill in the values (see below)
./.venv/bin/python check_connectivity.py               # STEP 0 — ping the 3 models
./.venv/bin/python run_demo.py                          # acceptance: 3 cases must pass
./.venv/bin/python -m uvicorn server:app --port 8000
```

### 2. Frontend (Next.js, port 3000)

```bash
pnpm install                    # (or npm install)
cp .env.example .env.local      # add your Clerk keys (or leave blank for dev mode)
./node_modules/.bin/next dev    # http://localhost:3000
```

The browser hits same-origin `/api/*`, which `next.config.ts` rewrites to `BACKEND_ORIGIN`
(default `http://127.0.0.1:8000`) — so the whole app works behind one origin, and SSE
streams pass through uncompressed.

---

## Environment variables

**Frontend (`.env.local`)**

| Variable | Purpose |
|----------|---------|
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | Clerk publishable key (enables auth; blank ⇒ dev mode) |
| `CLERK_SECRET_KEY` | Clerk secret key |
| `BACKEND_ORIGIN` | FastAPI origin for the `/api/*` rewrite (default `http://127.0.0.1:8000`) |
| `NEXT_PUBLIC_API_BASE` | Override the client API base (default `/api`) |

**Backend (`backend/.env`)**

| Variable | Purpose |
|----------|---------|
| `NEBIUS_API_KEY` | Nebius Token Factory key (planner / classifier / verifier) |
| `DATABASE_URL` | Neon Postgres pooler DSN (per-user checks: dashboard + history) |
| `TRADE_GOV_API_KEY` | trade.gov CSL screening key |
| `CLERK_JWT_ISSUER` | Clerk issuer for server-side session verification (e.g. `https://<slug>.clerk.accounts.dev`); derivable from the publishable key if unset |

> **Never commit real secrets.** `.env`, `.env.local` and `backend/.env` are gitignored;
> only the `*.env.example` templates are tracked.

---

## Deployment — Render (backend) + Netlify (frontend)

The repo ships the config; the account-linked steps run in each dashboard. Deploy the
**backend first** so you have its URL for the frontend.

1. **Database — [Neon](https://neon.tech).** Create a Postgres project, copy the pooler DSN,
   and create the table once: `cd backend && DATABASE_URL=<dsn> python checks_db.py`
   (idempotent `CREATE TABLE IF NOT EXISTS`).
2. **Backend — [Render](https://render.com)**, Blueprint [`render.yaml`](./render.yaml).
   New → Blueprint → pick this repo. Render provisions a persistent Python web service
   (`uvicorn server:app`, root `backend/`) and **prompts for the secrets** (`NEBIUS_API_KEY`,
   `DATABASE_URL`, `TRADE_GOV_API_KEY`, `CLERK_JWT_ISSUER`). Note the URL
   (`https://…onrender.com`). The `free` plan cold-starts after idle — bump `plan:` to
   `starter` for an always-warm demo, since a cold start stalls the first SSE run.
3. **Frontend — [Netlify](https://netlify.com)**, config [`netlify.toml`](./netlify.toml).
   Import from GitHub (Netlify detects Next.js + pnpm). In **Site → Environment** set
   `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, and **both**
   `NEXT_PUBLIC_API_BASE` and `BACKEND_ORIGIN` = your Render URL. Pointing the client base
   straight at Render streams SSE browser→Render directly, avoiding any proxy buffering.
4. **Auth — [Clerk](https://clerk.com).** Add your Netlify domain to the Clerk application
   and put the publishable/secret keys in Netlify.

> `render.yaml` marks every secret `sync: false`, so keys are entered in the dashboards,
> never committed. The backend CORS is currently open (`*`); tighten it to your Netlify
> origin once that URL is fixed.

---

## Honest limits

ClearPath is a decision-support tool, **not legal advice** and not a guarantee of regulatory
correctness. What it guarantees is narrower and real: every ruling carries its citations, the
deterministic engines and policy gate are reproducible, and the audit chain is tamper-evident.
Corroborate high-stakes rulings before you rely on them.
