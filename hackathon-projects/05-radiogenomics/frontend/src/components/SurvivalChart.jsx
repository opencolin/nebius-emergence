/**
 * Kaplan-Meier survival chart (pure SVG, no chart library).
 * Two step-curves: mutation-positive vs mutation-negative.
 */
export default function SurvivalChart({ months, mut, wt, gene }) {
  const W = 720, H = 420;
  const M = { top: 24, right: 24, bottom: 52, left: 62 };
  const iw = W - M.left - M.right;
  const ih = H - M.top - M.bottom;
  const maxMonth = months[months.length - 1];

  const x = (mo) => M.left + (mo / maxMonth) * iw;
  const y = (s) => M.top + (1 - s) * ih;

  // KM step path: horizontal to next x, then vertical drop to next survival
  const stepPath = (curve) => {
    let d = `M ${x(months[0])} ${y(curve[0])}`;
    for (let i = 1; i < curve.length; i++) {
      d += ` L ${x(months[i])} ${y(curve[i - 1])}`; // horizontal
      d += ` L ${x(months[i])} ${y(curve[i])}`;     // drop
    }
    return d;
  };

  const yTicks = [0, 0.25, 0.5, 0.75, 1];
  const MUT = "#f472b6";  // pink — mutant
  const WT = "#38bdf8";   // blue — wildtype

  return (
    <div className="chart-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} className="km-svg" role="img"
        aria-label={`Survival curve by ${gene} mutation status`}>
        {/* gridlines + y labels */}
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.left} y1={y(t)} x2={W - M.right} y2={y(t)} className="grid" />
            <text x={M.left - 10} y={y(t) + 4} className="axis-lbl" textAnchor="end">
              {Math.round(t * 100)}%
            </text>
          </g>
        ))}
        {/* x labels */}
        {months.map((mo) => (
          <text key={mo} x={x(mo)} y={H - M.bottom + 22} className="axis-lbl" textAnchor="middle">
            {mo}
          </text>
        ))}
        <text x={M.left + iw / 2} y={H - 8} className="axis-title" textAnchor="middle">
          Months since diagnosis
        </text>
        <text transform={`translate(16 ${M.top + ih / 2}) rotate(-90)`} className="axis-title" textAnchor="middle">
          Surviving
        </text>

        {/* median 50% reference */}
        <line x1={M.left} y1={y(0.5)} x2={W - M.right} y2={y(0.5)} className="median-ref" />

        {/* curves */}
        <path d={stepPath(wt.curve)} fill="none" stroke={WT} strokeWidth="2.5" />
        <path d={stepPath(mut.curve)} fill="none" stroke={MUT} strokeWidth="2.5" />

        {/* endpoint dots */}
        <circle cx={x(maxMonth)} cy={y(wt.curve[wt.curve.length - 1])} r="4" fill={WT} />
        <circle cx={x(maxMonth)} cy={y(mut.curve[mut.curve.length - 1])} r="4" fill={MUT} />
      </svg>

      <div className="legend">
        <span className="legend-item"><i style={{ background: MUT }} /> {gene} Mutant (n={mut.n})</span>
        <span className="legend-item"><i style={{ background: WT }} /> {gene} Wild-type (n={wt.n})</span>
      </div>
    </div>
  );
}
