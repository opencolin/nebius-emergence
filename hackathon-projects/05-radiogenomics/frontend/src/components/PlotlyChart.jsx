import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

// Dark-theme overrides applied to whatever figure Craft's generate_plotly_chart returned.
const COLORWAY = ["#f472b6", "#38bdf8", "#2dd4bf", "#7c8bf0", "#f5b971"];

export default function PlotlyChart({ figure }) {
  const ref = useRef(null);

  useEffect(() => {
    if (!ref.current || !figure) return;
    const data = figure.data.map((t) => {
      const trace = { ...t };
      if (trace.marker) trace.marker = { ...trace.marker, color: undefined }; // let colorway apply
      return trace;
    });
    const layout = {
      ...figure.layout,
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { color: "#c7d2e8", family: "Inter, system-ui, sans-serif" },
      colorway: COLORWAY,
      title: { text: figure.layout?.title?.text || figure.layout?.title, font: { color: "#e8edf7", size: 15 } },
      margin: { t: 44, r: 16, b: 48, l: 56 },
      legend: { orientation: "h", y: -0.2 },
      xaxis: { ...figure.layout?.xaxis, gridcolor: "#26314f", zerolinecolor: "#26314f" },
      yaxis: { ...figure.layout?.yaxis, gridcolor: "#26314f", zerolinecolor: "#26314f" },
    };
    Plotly.react(ref.current, data, layout, { displayModeBar: false, responsive: true });
    return () => { if (ref.current) Plotly.purge(ref.current); };
  }, [figure]);

  return <div ref={ref} className="plotly-host" />;
}
