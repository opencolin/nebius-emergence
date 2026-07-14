import { useEffect, useState } from "react";
import { api } from "../api.js";
import SurvivalChart from "./SurvivalChart.jsx";
import StatCards from "./StatCards.jsx";
import MatchedCohortTable from "./MatchedCohortTable.jsx";
import ImagingPanel from "./ImagingPanel.jsx";
import ProvenancePanel from "./ProvenancePanel.jsx";

export default function SurvivalExplorer() {
  const [cancers, setCancers] = useState([]);
  const [cancer, setCancer] = useState("");
  const [genes, setGenes] = useState([]);
  const [gene, setGene] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.cancers().then((r) => { setCancers(r.cancers); if (r.cancers[0]) setCancer(r.cancers[0].id); })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!cancer) return;
    api.genes(cancer).then((r) => { setGenes(r.genes); setGene(r.genes[0] || ""); })
      .catch((e) => setError(e.message));
  }, [cancer]);

  useEffect(() => {
    if (!cancer || !gene) return;
    setLoading(true); setError("");
    api.cohort(cancer, gene).then(setData).catch((e) => setError(e.message)).finally(() => setLoading(false));
  }, [cancer, gene]);

  const ratio = data?.summary?.medianRatio;

  return (
    <>
      <div className="controls">
        <label><span>Cancer type</span>
          <select value={cancer} onChange={(e) => setCancer(e.target.value)}>
            {cancers.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
        </label>
        <label><span>Gene / biomarker</span>
          <select value={gene} onChange={(e) => setGene(e.target.value)}>
            {genes.map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </label>
        {gene === "IDH1" && <div className="hint">Try <b>IDH1</b> in Glioma — the textbook virtual-biopsy signal.</div>}
      </div>

      {error && <div className="error">⚠ {error}</div>}
      {loading && <div className="loading">Assembling cohort…</div>}

      {data && !loading && (
        <main className="content">
          <StatCards data={data} />
          {ratio && data.summary.strongSignal && (
            <div className="insight">
              <b>{data.gene} {data.summary.medianMut > data.summary.medianWt ? "mutation" : "wild-type"}</b> is associated with{" "}
              <b>{data.summary.medianMut > data.summary.medianWt ? `${ratio}× longer` : `${(1 / ratio).toFixed(1)}× shorter`}</b>{" "}
              median survival in {data.cancer.label.split(" — ")[0]}. A pattern this strong is exactly what a
              "read the genetics from the image" model would learn.
            </div>
          )}
          <div className="grid-2">
            <div className="panel">
              <h3 className="panel-title">Survival by {data.gene} status</h3>
              <SurvivalChart months={data.months} mut={data.mut} wt={data.wt} gene={data.gene} />
            </div>
            <ImagingPanel cancer={data.cancer} />
          </div>
          <MatchedCohortTable patients={data.matchedPatients} />
          <ProvenancePanel provenance={data.provenance} mode={data.mode} />
          <p className="disclaimer">{data.dataNote}</p>
        </main>
      )}
    </>
  );
}
