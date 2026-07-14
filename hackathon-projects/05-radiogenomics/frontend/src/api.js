const base = "/api";

async function get(path) {
  const res = await fetch(base + path);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.error || `Request failed: ${res.status}`);
  }
  return res.json();
}

function qs(filters) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) {
    if (k === "genes") {
      for (const [g, status] of Object.entries(v)) if (status && status !== "any") p.set(`gene_${g}`, status);
    } else if (v != null && v !== "" && v !== "all") {
      p.set(k, v);
    }
  }
  return p.toString();
}

export const api = {
  cancers: () => get("/cancers"),
  genes: (cancer) => get(`/genes?cancer=${encodeURIComponent(cancer)}`),
  cohort: (cancer, gene) =>
    get(`/cohort?cancer=${encodeURIComponent(cancer)}&gene=${encodeURIComponent(gene)}`),
  builderMeta: () => get("/builder/meta"),
  builderQuery: (filters) => get(`/builder/query?${qs(filters)}`),
  exportUrl: (filters) => `${base}/builder/export.csv?${qs(filters)}`,
  agentExamples: () => get("/agent/examples"),
  agentAsk: (q) => get(`/agent/ask?q=${encodeURIComponent(q)}`),
};
