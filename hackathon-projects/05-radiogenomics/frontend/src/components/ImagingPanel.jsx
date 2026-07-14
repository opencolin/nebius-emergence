export default function ImagingPanel({ cancer }) {
  const max = Math.max(...cancer.imaging.map((m) => m.patients), 1);
  return (
    <div className="panel">
      <h3 className="panel-title">Imaging available in IDC <span className="tag tag-teal">2nd database</span></h3>
      <p className="panel-note">
        These same patients already have scans — the raw material for a future
        image → mutation model (a real "virtual biopsy").
      </p>
      <div className="bars">
        {cancer.imaging.map((m) => (
          <div key={m.modality} className="bar-row">
            <span className="bar-label">{m.modality}</span>
            <span className="bar-track">
              <span className="bar-fill" style={{ width: `${(m.patients / max) * 100}%` }} />
            </span>
            <span className="bar-val">{m.patients}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
