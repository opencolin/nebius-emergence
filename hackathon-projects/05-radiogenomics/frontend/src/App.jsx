import { useState } from "react";
import SurvivalExplorer from "./components/SurvivalExplorer.jsx";
import CohortBuilder from "./components/CohortBuilder.jsx";
import AgentConsole from "./components/AgentConsole.jsx";

const TABS = [
  { id: "explorer", label: "Survival Explorer", hint: "See the signal" },
  { id: "builder", label: "Cohort Builder", hint: "Filter · analyze · export" },
  { id: "agent", label: "Ask (AI Agent)", hint: "English → Craft → answer" },
];

export default function App() {
  const [tab, setTab] = useState("explorer");

  return (
    <div className="app">
      <header className="hero">
        <div className="brand">
          <span className="logo">🧬🩻</span>
          <div>
            <h1>RadioGenomics Bridge</h1>
            <p className="tagline">
              Cancer patients get <b>scanned</b> and <b>genetically profiled</b> into two disconnected databases.
              This tool bridges them — turning weeks of manual cohort-assembly into seconds.
            </p>
          </div>
        </div>
        <nav className="tabs">
          {TABS.map((t) => (
            <button key={t.id} className={tab === t.id ? "tab tab-on" : "tab"} onClick={() => setTab(t.id)}>
              <span className="tab-label">{t.label}</span>
              <span className="tab-hint">{t.hint}</span>
            </button>
          ))}
        </nav>
      </header>

      {tab === "explorer" && <SurvivalExplorer />}
      {tab === "builder" && <CohortBuilder />}
      {tab === "agent" && <AgentConsole />}

      <footer className="foot">
        Data via <b>Craft</b> (Nebius Emergence AI) · IDC Imaging Data Commons + PanCancer Atlas (TCGA) ·
        Kaplan-Meier & log-rank computed from real per-patient records · Research/education only
      </footer>
    </div>
  );
}
