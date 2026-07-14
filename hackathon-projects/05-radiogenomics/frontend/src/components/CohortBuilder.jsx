import { useEffect, useState } from "react";
import { api } from "../api.js";
import KMChartRaw from "./KMChartRaw.jsx";

const GENES = ["IDH1", "TP53", "ATRX", "EGFR", "PTEN"];
const fmtMed = (m) => (m == null ? "not reached" : `${m} mo`);
const fmtP = (p) => (p < 0.001 ? p.toExponential(1) : p.toFixed(3));

export default function CohortBuilder() {
  const [meta, setMeta] = useState(null);
  const [filters, setFilters] = useState({
    cancer: "all", sex: "all", grade: "all", imaged: "all",
    ageMin: "", ageMax: "", stratifyBy: "IDH1",
    genes: { IDH1: "any", TP53: "any", ATRX: "any", EGFR: "any", PTEN: "any" },
  });
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  useEffect(() => { api.builderMeta().then(setMeta).catch((e) => setErr(e.message)); }, []);

  useEffect(() => {
    api.builderQuery(filters).then(setData).catch((e) => setErr(e.message));
  }, [filters]);

  const set = (k, v) => setFilters((f) => ({ ...f, [k]: v }));
  const setGene = (g, v) => setFilters((f) => ({ ...f, genes: { ...f.genes, [g]: v } }));
  const reset = () => setFilters({
    cancer: "all", sex: "all", grade: "all", imaged: "all", ageMin: "", ageMax: "", stratifyBy: "IDH1",
    genes: { IDH1: "any", TP53: "any", ATRX: "any", EGFR: "any", PTEN: "any" },
  });

  if (err) return <div className="error">⚠ {err}</div>;
  if (!meta || !data) return <div className="loading">Loading cohort…</div>;

  const strong = data.logRank.p < 0.05;

  return (
    <div className="builder">
      {/* Filters */}
      <aside className="filters">
        <div className="filters-head">
          <h3>Filters</h3>
          <button className="reset-btn" onClick={reset}>Reset</button>
        </div>

        <label className="fld"><span>Subtype</span>
          <select value={filters.cancer} onChange={(e) => set("cancer", e.target.value)}>
            <option value="all">All glioma</option>
            <option value="GBM">GBM (grade IV)</option>
            <option value="LGG">Lower-grade (LGG)</option>
          </select>
        </label>

        <label className="fld"><span>Stratify survival by</span>
          <select value={filters.stratifyBy} onChange={(e) => set("stratifyBy", e.target.value)}>
            {GENES.map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </label>

        <div className="fld"><span>Require mutation status</span>
          <div className="gene-filters">
            {GENES.map((g) => (
              <div key={g} className="gene-row">
                <span className="gene-name">{g}</span>
                <div className="seg">
                  {["any", "mut", "wt"].map((opt) => (
                    <button key={opt}
                      className={filters.genes[g] === opt ? "seg-on" : ""}
                      onClick={() => setGene(g, opt)}>
                      {opt === "any" ? "Any" : opt === "mut" ? "Mut" : "WT"}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <label className="fld"><span>Grade</span>
          <select value={filters.grade} onChange={(e) => set("grade", e.target.value)}>
            <option value="all">All</option>
            <option value="G2">G2</option>
            <option value="G3">G3</option>
            <option value="NA">Not recorded</option>
          </select>
        </label>

        <label className="fld"><span>Sex</span>
          <select value={filters.sex} onChange={(e) => set("sex", e.target.value)}>
            <option value="all">All</option>
            <option value="M">Male</option>
            <option value="F">Female</option>
          </select>
        </label>

        <div className="fld"><span>Age at diagnosis</span>
          <div className="age-row">
            <input type="number" placeholder="min" value={filters.ageMin} onChange={(e) => set("ageMin", e.target.value)} />
            <span>–</span>
            <input type="number" placeholder="max" value={filters.ageMax} onChange={(e) => set("ageMax", e.target.value)} />
          </div>
        </div>

        <label className="fld check">
          <input type="checkbox" checked={filters.imaged === "yes"} onChange={(e) => set("imaged", e.target.checked ? "yes" : "all")} />
          <span>Only patients with imaging</span>
        </label>

        <a className="export-btn" href={api.exportUrl(filters)} download>⬇ Download cohort CSV</a>
        <p className="filters-foot">Exports every matched patient in the current filter — the dataset a lab would otherwise assemble by hand over 1–2 weeks.</p>
      </aside>

      {/* Results */}
      <section className="results">
        <div className="builder-stats">
          <div className="bstat"><div className="bstat-v">{data.total}</div><div className="bstat-l">patients in cohort</div></div>
          <div className="bstat"><div className="bstat-v">{data.imaged}</div><div className="bstat-l">with imaging</div></div>
          <div className="bstat"><div className="bstat-v">{data.deaths}</div><div className="bstat-l">deaths</div></div>
          <div className={`bstat ${strong ? "sig" : ""}`}>
            <div className="bstat-v">p = {fmtP(data.logRank.p)}</div>
            <div className="bstat-l">log-rank ({strong ? "significant" : "n.s."})</div>
          </div>
        </div>

        <div className="panel">
          <h3 className="panel-title">Survival by {data.stratifyBy} status
            <span className="tag">real-time Kaplan-Meier</span></h3>
          {data.groups.mut.n > 0 && data.groups.wt.n > 0 ? (
            <>
              <KMChartRaw mut={data.groups.mut} wt={data.groups.wt} stratifyBy={data.stratifyBy} />
              <div className="median-row">
                <span className="med-pink">Mutant median: <b>{fmtMed(data.groups.mut.median)}</b> ({data.groups.mut.events} deaths / {data.groups.mut.n})</span>
                <span className="med-blue">Wild-type median: <b>{fmtMed(data.groups.wt.median)}</b> ({data.groups.wt.events} deaths / {data.groups.wt.n})</span>
              </div>
            </>
          ) : (
            <p className="panel-note">Not enough patients in both groups to plot survival — loosen the filters.</p>
          )}
        </div>

        <div className="panel">
          <h3 className="panel-title">Cohort ({data.total} patients{data.patients.length < data.total ? `, showing first ${data.patients.length}` : ""})</h3>
          <div className="table-scroll">
            <table className="cohort-table">
              <thead>
                <tr><th>Patient</th><th>Subtype</th><th>Mutations</th><th>Survival</th><th>Status</th><th>Age</th><th>Grade</th><th>Sex</th><th>Imaging</th></tr>
              </thead>
              <tbody>
                {data.patients.map((p) => (
                  <tr key={p.barcode}>
                    <td className="mono">{p.barcode}</td>
                    <td>{p.cancer}</td>
                    <td className="muts">{p.mutations.length ? p.mutations.map((m) => <span key={m} className="chip">{m}</span>) : <span className="chip chip-none">none</span>}</td>
                    <td>{p.survivalMo} mo</td>
                    <td><span className={p.status === "Alive" ? "status-alive" : "status-dead"}>{p.status}</span></td>
                    <td>{p.age}</td>
                    <td>{p.grade}</td>
                    <td>{p.sex}</td>
                    <td>{p.imaged ? <span className="img-yes">✓ scan</span> : <span className="img-no">—</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
