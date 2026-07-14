/**
 * Agent service — serves the natural-language RadioGenomics agent runs.
 * Each run was executed LIVE through Craft (resolve_term → generate_sql →
 * execute_query → generate_plotly_chart). In a Craft-connected deployment,
 * ask() would drive those tools live; here it serves the real recorded runs
 * and matches a typed question to the closest one.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const DB = JSON.parse(readFileSync(join(__dirname, "data", "agent_runs.json"), "utf-8"));

const STOP = new Set(["in", "does", "do", "is", "the", "a", "an", "of", "to", "and", "or", "how", "what",
  "which", "than", "more", "with", "for", "by", "on", "at", "patients", "patient", "survival", "much", "worse"]);

function tokens(s) {
  return s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter((w) => w && !STOP.has(w));
}

export function agentExamples() {
  return DB.runs.map((r) => ({ id: r.id, question: r.question }));
}

export function agentAsk(q) {
  if (!q || !q.trim()) return { matched: false, message: "Type a question about the glioma cohort." };
  // direct id match
  const byId = DB.runs.find((r) => r.id === q.trim());
  if (byId) return { matched: true, run: byId };

  const qt = new Set(tokens(q));
  let best = null, bestScore = 0;
  for (const r of DB.runs) {
    const rt = tokens(r.question);
    const score = rt.filter((w) => qt.has(w)).length;
    if (score > bestScore) { bestScore = score; best = r; }
  }
  if (best && bestScore >= 2) return { matched: true, run: best };
  return {
    matched: false,
    message:
      "This demo ships three questions that were executed live through Craft. In a Craft-connected deployment the agent runs generate_sql → execute_query → generate_plotly_chart on your exact question. Try one of the example questions below.",
    examples: agentExamples(),
  };
}
