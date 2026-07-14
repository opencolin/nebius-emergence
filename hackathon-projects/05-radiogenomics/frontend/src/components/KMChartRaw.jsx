/**
 * Kaplan-Meier chart from raw product-limit step data.
 * Each group provides curve = [{m: months, s: survival}], monotonically stepping down.
 */
export default function KMChartRaw({ mut, wt, stratifyBy }) {
  const W = 720, H = 400;
  const M = { top: 20, right: 20, bottom: 50, left: 58 };
  const iw = W - M.left - M.right;
  const ih = H - M.top - M.bottom;

  const allM = [...mut.curve, ...wt.curve].map((p) => p.m);
  const maxMonth = Math.max(60, Math.ceil(Math.max(...allM, 1) / 12) * 12);

  const x = (m) => M.left + (m / maxMonth) * iw;
  const y = (s) => M.top + (1 - s) * ih;

  const stepPath = (curve) => {
    if (!curve.length) return "";
    let d = `M ${x(curve[0].m)} ${y(curve[0].s)}`;
    for (let i = 1; i < curve.length; i++) {
      d += ` L ${x(curve[i].m)} ${y(curve[i - 1].s)} L ${x(curve[i].m)} ${y(curve[i].s)}`;
    }
    return d;
  };

  const yTicks = [0, 0.25, 0.5, 0.75, 1];
  const xTicks = [];
  for (let m = 0; m <= maxMonth; m += 12) xTicks.push(m);
  const MUT = "#f472b6", WT = "#38bdf8";

  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} className="km-svg" role="img" aria-label={`Survival by ${stratifyBy}`}>
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.left} y1={y(t)} x2={W - M.right} y2={y(t)} className="grid" />
            <text x={M.left - 10} y={y(t) + 4} className="axis-lbl" textAnchor="end">{Math.round(t * 100)}%</text>
          </g>
        ))}
        {xTicks.map((m) => (
          <text key={m} x={x(m)} y={H - M.bottom + 20} className="axis-lbl" textAnchor="middle">{m}</text>
        ))}
        <text x={M.left + iw / 2} y={H - 6} className="axis-title" textAnchor="middle">Months since diagnosis</text>
        <line x1={M.left} y1={y(0.5)} x2={W - M.right} y2={y(0.5)} className="median-ref" />
        <path d={stepPath(wt.curve)} fill="none" stroke={WT} strokeWidth="2.5" />
        <path d={stepPath(mut.curve)} fill="none" stroke={MUT} strokeWidth="2.5" />
      </svg>
      <div className="legend">
        <span className="legend-item"><i style={{ background: MUT }} /> {stratifyBy} Mutant (n={mut.n})</span>
        <span className="legend-item"><i style={{ background: WT }} /> {stratifyBy} Wild-type (n={wt.n})</span>
      </div>
    </div>
  );
}
