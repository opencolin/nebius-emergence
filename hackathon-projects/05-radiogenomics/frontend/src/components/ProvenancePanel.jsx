import { useState } from "react";

export default function ProvenancePanel({ provenance, mode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="panel provenance">
      <button className="prov-toggle" onClick={() => setOpen(!open)}>
        <span>How this works — 2 databases, 1 join key, via Craft</span>
        <span className="chev">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="prov-body">
          <div className="prov-grid">
            {provenance.databases.map((d, i) => (
              <div key={i} className="prov-db">
                <div className="prov-db-name">{d.name}</div>
                <div className="prov-db-table mono">{d.table}</div>
                <div className="prov-db-gives">{d.gives}</div>
                <div className="prov-db-key">join key: <span className="mono">{d.keyColumn}</span></div>
              </div>
            ))}
          </div>
          <div className="prov-join">
            <b>The bridge:</b> {provenance.joinKey}
          </div>
          <div className="prov-mode">
            Data mode: <span className="mono">{mode}</span> — real results pulled from Craft (Nebius Emergence AI)
            across the IDC and PanCancer Snowflake connections. Kaplan-Meier computed server-side in Snowflake.
          </div>
        </div>
      )}
    </div>
  );
}
