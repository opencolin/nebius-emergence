/**
 * Live Craft client — talks to the Craft MCP server (Nebius Emergence AI) over
 * HTTP JSON-RPC, using the OAuth token that Claude Code stored when you added the
 * Craft MCP server. Refreshes the access token via Keycloak when it expires, so
 * the agent stays live indefinitely.
 *
 * This is what makes the "Ask" tab answer ANY question live, not just the baked ones.
 */
import { execSync } from "node:child_process";

const MCP_URL = "https://nebius.emergence.ai/mcp";
const PROJECT_ID = process.env.CRAFT_PROJECT_ID || "90a91c92-6cba-4a78-99df-d17f5e757c78";
const CLIENT_ID = "em-runtime-mcp";

let cached = null; // { accessToken, refreshToken, expiresAt, tokenUrl }
let initialized = false;

function readTokenFromKeychain() {
  const blob = execSync(`security find-generic-password -s "Claude Code-credentials" -w`, { encoding: "utf8", timeout: 8000 });
  const j = JSON.parse(blob.trim());
  const key = Object.keys(j.mcpOAuth || {}).find(
    (k) => /craft/i.test(k) || /emergence|nebius/i.test(JSON.stringify(j.mcpOAuth[k]))
  );
  if (!key) throw new Error("Craft OAuth entry not found in Claude Code credentials");
  const e = j.mcpOAuth[key];
  const authServer = e.discoveryState?.authorizationServerUrl || "https://runtime.prod.emergence.ai/keycloak/realms/hub";
  return {
    accessToken: e.accessToken,
    refreshToken: e.refreshToken,
    expiresAt: e.expiresAt,
    tokenUrl: `${authServer}/protocol/openid-connect/token`,
  };
}

async function refresh(tok) {
  const res = await fetch(tok.tokenUrl, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "refresh_token", refresh_token: tok.refreshToken, client_id: CLIENT_ID }),
  });
  if (!res.ok) throw new Error(`token refresh failed: ${res.status}`);
  const j = await res.json();
  return {
    accessToken: j.access_token,
    refreshToken: j.refresh_token || tok.refreshToken,
    expiresAt: Date.now() + (j.expires_in || 300) * 1000,
    tokenUrl: tok.tokenUrl,
  };
}

async function getAccessToken() {
  if (!cached) cached = readTokenFromKeychain();
  if (Date.now() > cached.expiresAt - 60_000) {
    try { cached = await refresh(cached); }
    catch { cached = readTokenFromKeychain(); } // fall back to a fresh keychain read
  }
  return cached.accessToken;
}

async function rpc(method, params, { notification = false } = {}) {
  const token = await getAccessToken();
  const body = { jsonrpc: "2.0", method, ...(notification ? {} : { id: Math.floor(Math.random() * 1e9) }), ...(params ? { params } : {}) };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 90_000);
  let res;
  try {
    res = await fetch(MCP_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "Authorization": `Bearer ${token}`,
        "X-Project-ID": PROJECT_ID,
      },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
  } catch (e) { clearTimeout(timer); throw e; }

  if (notification) { clearTimeout(timer); try { await res.body?.cancel(); } catch {} return { status: res.status }; }

  const ct = res.headers.get("content-type") || "";
  if (!ct.includes("text/event-stream")) {
    clearTimeout(timer);
    const text = await res.text();
    let msg; try { msg = JSON.parse(text); } catch { throw new Error(`bad response: ${text.slice(0, 160)}`); }
    if (msg.error) throw new Error(msg.error.message || JSON.stringify(msg.error));
    return msg.result;
  }

  // Stream SSE, parsing each complete line; return as soon as a JSON-RPC result/error arrives.
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  const handle = (line) => {
    if (!line.startsWith("data:")) return undefined;
    let msg = null; try { msg = JSON.parse(line.slice(5).trim()); } catch { return undefined; }
    if (msg.error) throw new Error(msg.error.message || JSON.stringify(msg.error));
    if (msg.result !== undefined) return { value: msg.result };
    return undefined;
  };
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl).replace(/\r$/, ""); buf = buf.slice(nl + 1);
        const hit = handle(line);
        if (hit) return hit.value;
      }
    }
    const hit = handle(buf.replace(/\r$/, "")); // flush trailing line
    if (hit) return hit.value;
  } finally { clearTimeout(timer); try { await reader.cancel(); } catch {} }
  throw new Error("stream ended without a result");
}

async function ensureInit() {
  if (initialized) return;
  await rpc("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "radiogenomics-bridge", version: "1.0.0" } });
  await rpc("notifications/initialized", undefined, { notification: true });
  initialized = true;
}

/** Call a Craft tool and return its unwrapped JSON payload. */
export async function callTool(name, args = {}) {
  await ensureInit();
  const result = await rpc("tools/call", { name, arguments: args });
  // Unwrap: prefer the JSON text content; fall back to structuredContent.
  const textItem = result?.content?.find((c) => c.type === "text");
  if (textItem) {
    try { return JSON.parse(textItem.text); } catch { /* not JSON, fall through */ }
  }
  return result?.structuredContent ?? result;
}

// ---- Typed helpers used by the live agent ----
export const CONNECTIONS = {
  genomics: { slug: "pancancer-atlas-1-90a91c92", schema: { schema_name: "PANCANCER_ATLAS_FILTERED", schema_fqn: "pancancer-atlas-1-90a91c92.PANCANCER_ATLAS_1.PANCANCER_ATLAS_FILTERED" }, label: "PanCancer Atlas — genomics + clinical" },
  imaging: { slug: "idc-90a91c92", schema: { schema_name: "IDC_V17", schema_fqn: "idc-90a91c92.IDC.IDC_V17" }, label: "IDC — imaging (digital pathology)" },
};

export const craft = {
  helloWorld: () => callTool("hello_world"),
  resolveTerm: (term) => callTool("resolve_term", { term }),
  generateSql: (question, conn) => callTool("generate_sql", { question, connection: conn.slug, schema: conn.schema }),
  executeQuery: (sql, conn) => callTool("execute_query", { sql, connection: conn.slug, max_rows: 100 }),
  getResultPage: (artifact_fqn, limit = 50) => callTool("get_result_page", { artifact_fqn, limit }),
  generatePlotlyChart: (data, chart_type, options) => callTool("generate_plotly_chart", { data, chart_type, options }),
};

export async function craftAvailable() {
  try { await craft.helloWorld(); return true; } catch { return false; }
}
