import express from "express";
import cors from "cors";
import { listCancers, listGenes, getCohort, MODE } from "./craftService.js";
import { builderMeta, buildCohort, exportCsv } from "./cohortBuilder.js";
import { agentExamples, agentAsk } from "./agentService.js";
import { liveAsk } from "./liveAgent.js";

const app = express();
const PORT = process.env.PORT || 5174;

app.use(cors());

app.get("/api/health", (_req, res) => res.json({ ok: true, mode: MODE }));

// ---- Cohort Builder (filter → survival + export) ----
function parseFilters(q) {
  const genes = {};
  for (const g of ["IDH1", "TP53", "ATRX", "EGFR", "PTEN"]) {
    if (q[`gene_${g}`]) genes[g] = q[`gene_${g}`]; // 'mut' | 'wt' | 'any'
  }
  return {
    cancer: q.cancer,
    sex: q.sex,
    grade: q.grade,
    imaged: q.imaged,
    ageMin: q.ageMin != null && q.ageMin !== "" ? Number(q.ageMin) : null,
    ageMax: q.ageMax != null && q.ageMax !== "" ? Number(q.ageMax) : null,
    stratifyBy: q.stratifyBy,
    genes,
  };
}

app.get("/api/builder/meta", (_req, res) => res.json(builderMeta()));

app.get("/api/builder/query", (req, res) => {
  try {
    res.json(buildCohort(parseFilters(req.query)));
  } catch (err) {
    res.status(400).json({ error: err.message });
  }
});

app.get("/api/builder/export.csv", (req, res) => {
  const csv = exportCsv(parseFilters(req.query));
  res.setHeader("Content-Type", "text/csv");
  res.setHeader("Content-Disposition", 'attachment; filename="radiogenomics_cohort.csv"');
  res.send(csv);
});

// ---- Natural-language Agent (Craft-orchestrated) ----
app.get("/api/agent/examples", (_req, res) => res.json({ examples: agentExamples() }));

// Cache-first: curated/example questions answer instantly. Anything else goes LIVE
// through Craft (generate_sql → execute_query → generate_plotly_chart) — slower (~30-60s).
app.get("/api/agent/ask", async (req, res) => {
  const q = req.query.q || "";
  const cached = agentAsk(q);
  if (cached.matched) return res.json({ ...cached, live: false });
  try {
    const run = await liveAsk(q);
    return res.json({ matched: true, live: true, run });
  } catch (err) {
    return res.json({
      matched: false,
      message: `The live Craft agent couldn't complete that question (${err.message}). Try an example question below, or rephrase.`,
      examples: agentExamples(),
    });
  }
});

app.get("/api/cancers", (_req, res) => {
  res.json({ cancers: listCancers() });
});

app.get("/api/genes", (req, res) => {
  const { cancer } = req.query;
  if (!cancer) return res.status(400).json({ error: "cancer query param required" });
  res.json({ cancer, genes: listGenes(cancer) });
});

app.get("/api/cohort", async (req, res) => {
  const { cancer, gene } = req.query;
  if (!cancer || !gene) return res.status(400).json({ error: "cancer and gene query params required" });
  try {
    const payload = await getCohort(cancer, gene);
    res.json(payload);
  } catch (err) {
    res.status(404).json({ error: err.message });
  }
});

app.listen(PORT, () => {
  console.log(`RadioGenomics Bridge API  ->  http://localhost:${PORT}  (mode: ${MODE})`);
});
