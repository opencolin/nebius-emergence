function fmtMedian(mo) {
  if (mo == null) return "not reached";
  if (mo >= 60) return `${mo} mo`;
  return `${mo} mo`;
}

export default function StatCards({ data }) {
  const s = data.summary;
  const cards = [
    {
      label: "Matched cohort",
      value: s.genomicCohort.toLocaleString(),
      sub: `patients with ${data.gene} status + survival`,
      tone: "indigo",
    },
    {
      label: `Median survival — ${data.gene} Mutant`,
      value: fmtMedian(s.medianMut),
      sub: `${data.mut.events} deaths / ${data.mut.n}`,
      tone: "pink",
    },
    {
      label: `Median survival — Wild-type`,
      value: fmtMedian(s.medianWt),
      sub: `${data.wt.events} deaths / ${data.wt.n}`,
      tone: "blue",
    },
    {
      label: "Imaging available",
      value: data.cancer.imagingTotal.toLocaleString(),
      sub: "same patients, scans in IDC",
      tone: "teal",
    },
  ];

  return (
    <div className="stat-grid">
      {cards.map((c) => (
        <div key={c.label} className={`stat-card ${c.tone}`}>
          <div className="stat-label">{c.label}</div>
          <div className="stat-value">{c.value}</div>
          <div className="stat-sub">{c.sub}</div>
        </div>
      ))}
    </div>
  );
}
