import { useEffect, useState } from "react";
import { api } from "../api.js";
import PlotlyChart from "./PlotlyChart.jsx";

const CONN_LABEL = {
  "pancancer-atlas-1": "PanCancer Atlas — genomics + clinical",
  "idc": "IDC — imaging (digital pathology)",
};

const TOOL_META = {
  resolve_term: { icon: "📖", label: "Craft · resolve_term", desc: "semantic layer" },
  generate_sql: { icon: "🧠", label: "Craft · generate_sql", desc: "English → SQL" },
  execute_query: { icon: "⚡", label: "Craft · execute_query", desc: "live Snowflake" },
  generate_plotly_chart: { icon: "📊", label: "Craft · generate_plotly_chart", desc: "auto-visualize" },
};

function StepCard({ step, chart }) {
  const meta = TOOL_META[step.tool] || { icon: "•", label: step.tool, desc: "" };
  const [showSql, setShowSql] = useState(false);
  return (
    <div className={`step ${step.status === "empty" ? "step-empty" : "step-ok"}`}>
      <div className="step-head">
        <span className="step-icon">{meta.icon}</span>
        <span className="step-label">{meta.label}</span>
        <span className="step-desc">{meta.desc}</span>
        <span className={`step-badge ${step.status}`}>{step.status === "empty" ? "no glossary" : "ok"}</span>
      </div>

      {step.tool === "resolve_term" && <div className="step-body muted-body">{step.output}</div>}

      {step.tool === "generate_sql" && (
        <div className="step-body">
          <button className="sql-toggle" onClick={() => setShowSql(!showSql)}>{showSql ? "▼ Hide SQL" : "▶ Show generated SQL"}</button>
          {showSql && <pre className="sql-block">{step.sql}</pre>}
          {step.assumptions && (
            <ul className="assumptions">{step.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
          )}
        </div>
      )}

      {step.tool === "execute_query" && (
        <div className="step-body">
          <div className="table-scroll">
            <table className="cohort-table small">
              <thead><tr>{step.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>{step.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className={typeof v === "number" ? "num" : ""}>{v}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      )}

      {step.tool === "generate_plotly_chart" && chart && (
        <div className="step-body"><PlotlyChart figure={chart} /></div>
      )}
    </div>
  );
}

export default function AgentConsole() {
  const [examples, setExamples] = useState([]);
  const [q, setQ] = useState("In glioma, does IDH1 mutation improve survival more in patients under 50?");
  const [result, setResult] = useState(null);
  const [visible, setVisible] = useState(0);
  const [running, setRunning] = useState(false);

  useEffect(() => { api.agentExamples().then((r) => setExamples(r.examples)); }, []);

  const ask = async (question) => {
    const query = question ?? q;
    setResult(null); setVisible(0); setRunning(true);
    const res = await api.agentAsk(query);
    setResult(res);
    setRunning(false);
    if (res.matched) {
      // reveal steps one at a time for a live-agent feel
      res.run.steps.forEach((_, i) => setTimeout(() => setVisible(i + 1), 450 * (i + 1)));
    }
  };

  return (
    <div className="agent">
      <div className="agent-intro">
        <h3>Ask the data in plain English</h3>
        <p>Your question is orchestrated through Craft — <b>resolve_term → generate_sql → execute_query → generate_plotly_chart</b> — and the agent shows every step, the SQL it ran, and the answer. Example questions answer instantly; <b>any other question runs live against Craft</b> (~30–60s).</p>
      </div>

      <div className="ask-bar">
        <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask()}
          placeholder="e.g. Which mutated gene is linked to the longest survival in lower-grade glioma?" />
        <button className="ask-btn" onClick={() => ask()} disabled={running}>{running ? "Running…" : "Ask"}</button>
      </div>
      {running && <div className="live-note">Running the Craft pipeline… new questions query Snowflake live and can take ~30–60s.</div>}

      <div className="chips">
        {examples.map((ex) => (
          <button key={ex.id} className="chip-ex" onClick={() => { setQ(ex.question); ask(ex.question); }}>{ex.question}</button>
        ))}
      </div>

      {result && !result.matched && (
        <div className="agent-nomatch">
          <p>{result.message}</p>
        </div>
      )}

      {result && result.matched && (
        <div className="agent-run">
          {visible >= result.run.steps.length && (
            <div className="agent-answer">
              <div className="answer-head">
                <span className="answer-tag">Answer</span>
                {result.live && <span className="live-badge">⚡ LIVE via Craft</span>}
                <span className="ds-badge">🔗 {CONN_LABEL[result.run.connection] || result.run.connection}</span>
              </div>
              <p>{result.run.answer}</p>
            </div>
          )}
          <div className="pipeline">
            {result.run.steps.slice(0, visible).map((s, i) => (
              <div key={i} className="pipe-row">
                <div className="pipe-line" />
                <StepCard step={s} chart={result.run.chart} />
              </div>
            ))}
            {visible < result.run.steps.length && <div className="pipe-running">running Craft pipeline…</div>}
          </div>
          <p className="agent-foot">Every number above was produced live by Craft against the PanCancer Atlas Snowflake connection — no hand-authored results.</p>
        </div>
      )}
    </div>
  );
}
