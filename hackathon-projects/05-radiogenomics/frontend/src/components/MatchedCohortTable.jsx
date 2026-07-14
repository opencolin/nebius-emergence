import { useState } from "react";

/**
 * Real scan thumbnail rendered from IDC's public DICOMweb (WADO-RS /rendered).
 * Falls back to a labelled placeholder if the image can't load.
 */
function ScanThumb({ thumbUrl, fullUrl, modality }) {
  const [failed, setFailed] = useState(false);
  if (!thumbUrl || failed) {
    return <div className="thumb thumb-fallback" title="Preview unavailable">🩻<span>{modality}</span></div>;
  }
  return (
    <a href={fullUrl} target="_blank" rel="noreferrer" className="thumb-link" title="Open full-resolution scan from IDC">
      <img className="thumb" src={thumbUrl} alt={`${modality} scan`} loading="lazy" onError={() => setFailed(true)} />
    </a>
  );
}

/**
 * The "bridge" made visible: real patients confirmed to exist in BOTH databases
 * — genetics (PanCancer) AND imaging (IDC) — with the actual scan rendered live.
 */
export default function MatchedCohortTable({ patients }) {
  if (!patients || patients.length === 0) return null;
  return (
    <div className="panel">
      <h3 className="panel-title">
        Matched patients <span className="tag">imaging + genetics + outcome</span>
      </h3>
      <p className="panel-note">
        Each row is one real TCGA patient present in <b>both</b> databases, linked by barcode.
        The thumbnail is the <b>actual scan</b>, rendered live from IDC's public image archive — click to open full-resolution.
      </p>
      <div className="table-scroll">
        <table className="cohort-table">
          <thead>
            <tr>
              <th>Scan</th>
              <th>Patient (TCGA barcode)</th>
              <th>Marker</th>
              <th>Survival</th>
              <th>Status</th>
              <th>Modality</th>
            </tr>
          </thead>
          <tbody>
            {patients.map((p) => (
              <tr key={p.barcode}>
                <td><ScanThumb thumbUrl={p.thumbUrl} fullUrl={p.fullUrl} modality={p.modality} /></td>
                <td className="mono">{p.barcode}</td>
                <td>
                  {p.gene !== "—" ? (
                    <span className={`pill ${p.group === "Mutant" ? "pill-mut" : "pill-wt"}`}>
                      {p.gene} {p.group}
                    </span>
                  ) : (
                    <span className="pill pill-neutral">{p.group}</span>
                  )}
                </td>
                <td>{p.survivalMo != null ? `${p.survivalMo} mo` : "—"}</td>
                <td>
                  {p.status !== "—" ? (
                    <span className={p.status === "Alive" ? "status-alive" : "status-dead"}>{p.status}</span>
                  ) : "—"}
                </td>
                <td>{p.modality}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
