# 🛡️ Dependency Risk Auditor

Cross-references package manifests found in a sample of public GitHub repos against
[deps.dev](https://deps.dev)-style package/advisory data, entirely through the CRAFT
(em-runtime) MCP server — no hand-written vulnerability list. A Google ADK agent (Nebius
Token Factory model) discovers both data schemas itself, finds manifest files, extracts
declared dependencies, and classifies each package as **VULNERABLE**, **CLEAN**, or
**UNCHECKED**, with charts and a written report. You watch it reason live.

This is a **standalone, flattened** build of the app (all modules at the repo root) so it
deploys cleanly to Streamlit Community Cloud.

## What it needs

| Credential | How |
| --- | --- |
| `NEBIUS_API_KEY` | Nebius Token Factory key — https://tokenfactory.nebius.com |
| Craft OAuth token | Generated locally once, then pasted into Streamlit secrets (see below) |

The Craft OAuth flow is an **interactive browser + `localhost` callback** — it works locally
but cannot run on a headless host. The deploy strategy is: authenticate **once locally** to
produce `.token_cache.json`, then hand that token to Streamlit Cloud as a secret. The app
writes it to disk on startup and the OAuth provider silently refreshes it (refresh_token
grant) without ever opening a browser. When the refresh token eventually expires, re-run
locally and update the secret.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\pip install -r requirements.txt
# macOS/Linux: .venv/bin/pip install -r requirements.txt
pip install -r requirements.txt

export NEBIUS_API_KEY=sk-...        # Windows PowerShell: $env:NEBIUS_API_KEY="sk-..."
streamlit run app.py
```

Click **Check connection** first — on the first run it opens a browser for Craft OAuth and
caches the token to `.token_cache.json`. Then run the default audit or type your own scope.

### CLI (optional)

```bash
python agent.py "["<audit scope>"]"
```

## Deploy to Streamlit Community Cloud

1. **Get Craft auth working locally first.** Run `streamlit run app.py`, click
   **Check connection**, complete the browser OAuth. You now have a valid `.token_cache.json`
   in this folder. Confirm a full audit runs end to end locally.

2. **Push this folder to GitHub** (the token cache and secrets are gitignored):
   ```bash
   git init
   git add .
   git commit -m "Dependency Risk Auditor"
   gh repo create dependency-risk-auditor --public --source=. --push
   ```

3. **Create the app** at https://share.streamlit.io → **New app** → pick your repo/branch,
   set **Main file path** to `app.py`.

4. **Add secrets** (Advanced settings → Secrets, or App → Settings → Secrets after deploy).
   Use `.streamlit/secrets.toml.example` as the template:
   ```toml
   NEBIUS_API_KEY = "sk-..."
   CRAFT_TOKEN_CACHE = '''
   <paste the ENTIRE contents of your local .token_cache.json here>
   '''
   ```

5. **Deploy.** The app reads those secrets, writes the token cache to disk, and runs without
   any browser step. On Streamlit Cloud you don't need to click "Check connection" — just run
   an audit.

> ⚠️ Never commit `.token_cache.json`, `.streamlit/secrets.toml`, or your API key. They live
> only in Streamlit secrets. `.gitignore` already excludes them.

## Known limits

- `deps.dev` covers only GO / NUGET / PYPI / MAVEN / NPM (no Cargo/Rust or RubyGems), and is a
  partial snapshot even there — a package absent from it is **UNCHECKED**, not "safe."
- The GitHub sample tables skew toward vendored `node_modules` copies over first-party
  manifests, so results depend on what the sample happens to contain.

## Layout

```
app.py          # Streamlit UI + secret bootstrap (entry point)
agent.py        # orchestration + CLI + per-run output files
llm.py          # ADK agent construction + run loop + report composition
prompts.py      # system instruction (schema, quoting rules, output spec)
craft_auth.py   # Craft OAuth (browser flow locally; token-cache reuse on Cloud)
craft_client.py # authenticated Craft MCP session + locked query path
charts.py       # Plotly figure spec -> PNG
config.py       # connection slugs, project id, OAuth + Nebius settings
```
