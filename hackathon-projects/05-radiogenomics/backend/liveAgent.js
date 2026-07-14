/**
 * Live agent — turns ANY English question into a real Craft run:
 *   resolve_term → generate_sql → execute_query → get_result_page → generate_plotly_chart
 * Returns the same shape as the baked runs so the frontend renders it identically.
 */
import { craft, CONNECTIONS } from "./craftClient.js";

const IMAGING_HINT = /\b(imag|scan|modalit|mri|ct|pet|dicom|patholog|slide|radiolog|series|collection)\b/i;

function unwrap(o) { return o && o.result && typeof o.result === "object" ? o.result : o; }

function pickConnection(q) {
  return IMAGING_HINT.test(q)
    ? { conn: CONNECTIONS.imaging, connId: "idc", term: "imaging modality" }
    : { conn: CONNECTIONS.genomics, connId: "pancancer-atlas-1", term: "overall survival" };
}

export async function liveAsk(question) {
  const { conn, connId, term } = pickConnection(question);
  const steps = [];

  // 1) resolve_term (semantic layer)
  let resolved = null;
  try { resolved = unwrap(await craft.resolveTerm(term)); } catch { /* non-fatal */ }
  const rt = resolved?.resolve_term;
  steps.push({
    tool: "resolve_term",
    input: term,
    status: rt?.definition ? "ok" : "empty",
    output: rt?.definition || `No stored definition for "${term}" in Craft's semantic layer — the agent proceeds from the ${conn.label} schema.`,
  });

  // 2) generate_sql
  const gs = unwrap(await craft.generateSql(question, conn));
  const sqlPayload = gs.generate_sql;
  if (!sqlPayload?.sql) throw new Error("generate_sql returned no SQL");
  steps.push({
    tool: "generate_sql",
    input: "English → SQL",
    status: "ok",
    sql: sqlPayload.sql,
    assumptions: sqlPayload.assumptions || [],
  });

  // 3) execute_query
  const ex = unwrap(await craft.executeQuery(sqlPayload.sql, conn));
  const artifact = ex.execute_query?.artifact_fqn;
  if (!artifact) throw new Error("execute_query returned no artifact");

  // 4) get_result_page
  const page = unwrap(await craft.getResultPage(artifact, 50));
  const preview = page.preview || page;
  const columns = preview.columns || [];
  const rows = (preview.rows || []).map((r) => r.map((v) => (v === null ? "" : v)));
  steps.push({
    tool: "execute_query",
    input: "run on live Snowflake, fetch rows",
    status: "ok",
    columns,
    rows: rows.slice(0, 20),
  });

  // 5) generate_plotly_chart
  let figure = null;
  try {
    const dataObjs = rows.slice(0, 50).map((r) => Object.fromEntries(columns.map((c, i) => {
      const raw = r[i];
      const num = typeof raw === "string" && raw !== "" && !isNaN(raw) ? Number(raw) : raw;
      return [c, num];
    })));
    const cr = unwrap(await craft.generatePlotlyChart(dataObjs, "bar", { title: question.slice(0, 80) }));
    // response nests plotly_json.plotly_json.{data,layout}
    const gp = cr.generate_plotly_chart || cr;
    figure = gp?.plotly_json?.plotly_json || gp?.plotly_json || null;
  } catch { /* chart is best-effort */ }
  steps.push({ tool: "generate_plotly_chart", input: "auto-visualize", status: figure ? "ok" : "empty" });

  return {
    id: "live",
    live: true,
    question,
    connection: connId,
    steps,
    chart: figure,
    answer: sqlPayload.explanation || "Query executed live via Craft — see the result table above.",
  };
}
