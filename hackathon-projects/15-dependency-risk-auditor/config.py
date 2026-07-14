"""Static configuration for the Dependency Risk Auditor agent."""
import os
from pathlib import Path

# --- MCP server (Craft / em-runtime, prod) ---
# This is the project the IDE's own Craft MCP session (.vscode/mcp.json) is authenticated
# against, and where both data connections below live. It is NOT the same project as
# seller_delivery_agent's (that one targets the dev runtime / eval-brazilian-e-commerce).
MCP_URL = "https://nebius.emergence.ai/mcp"
PROJECT_ID = "4a0624fc-575e-4c03-81af-6583e23176c5"
HEADERS = {"X-Project-ID": PROJECT_ID}

# --- Data connections ---
# The agent works across two connections, referenced by these short keys. The model passes a
# key ("github_repos"/"deps_dev") to ask_data/schema tools; the CraftClient resolves it to
# the slug + schema FQN. The model never handles slugs or raw SQL directly.
CONNECTIONS = {
    "github_repos": {
        "slug": "github-repos-4a0624fc",
        "schema_name": "GITHUB_REPOS",
        "schema_fqn": "github-repos-4a0624fc.GITHUB_REPOS.GITHUB_REPOS",
    },
    "deps_dev": {
        "slug": "deps-dev-v1-4a0624fc",
        "schema_name": "DEPS_DEV_V1",
        "schema_fqn": "deps-dev-v1-4a0624fc.DEPS_DEV_V1.DEPS_DEV_V1",
    },
}

# --- OAuth (static pre-registered client) ---
OAUTH_CLIENT_ID = "em-runtime-mcp"
OAUTH_METADATA_URL = (
    "https://runtime.prod.emergence.ai/keycloak/realms/hub/.well-known/openid-configuration"
)
# em-runtime-mcp is a statically pre-registered Keycloak client — its allowed redirect_uris
# are a fixed server-side allow-list, and only http://localhost:9876/callback is on it (the
# same port seller_delivery_agent and the IDE's own .vscode/mcp.json use). Any other port
# fails OAuth with "Invalid parameter: redirect_uri". The two apps just can't run the OAuth
# handshake at the exact same instant — the cached token afterward has no such conflict.
OAUTH_CALLBACK_PORT = 9876
OAUTH_SCOPES = "openid profile email organization"
TOKEN_CACHE_PATH = Path(__file__).parent / ".token_cache.json"

# --- Model backend (Nebius Token Factory, OpenAI-compatible, via ADK's LiteLlm wrapper) ---
NEBIUS_API_BASE = "https://api.tokenfactory.nebius.com/v1"
NEBIUS_API_KEY = os.environ.get("NEBIUS_API_KEY")
# Verified against GET /v1/models on 2026-07-11 — that guessed model name doesn't exist on
# Token Factory. Llama 3.3 has solid native tool-calling support, which matters here since
# the agent's job is chaining MCP tool calls. Override with NEBIUS_MODEL for a different one.
NEBIUS_MODEL = os.environ.get("NEBIUS_MODEL", "meta-llama/Llama-3.3-70B-Instruct")

# --- Audit scope ---
# Depth-over-breadth: pick a small fixed number of repos, but check EVERY dependency in
# each of their manifests (not a sample). Keeps runs bounded and the report comprehensive
# per repo. Tune via DRA_MAX_REPOS.
MAX_REPOS = int(os.environ.get("DRA_MAX_REPOS", "5"))

# --- Demo default ---
DEFAULT_QUESTION = (
    f"Select {MAX_REPOS} repositories that have a first-party package manifest "
    "(package.json, pom.xml, requirements.txt, Gemfile, Cargo.toml, or go.mod) at a root or "
    "shallow path, then for EACH selected repo extract ALL of its declared dependencies and "
    "check every one against deps.dev's advisory data. Produce a comprehensive per-repo "
    "breakdown of vulnerable / clean / unchecked packages, with charts."
)
