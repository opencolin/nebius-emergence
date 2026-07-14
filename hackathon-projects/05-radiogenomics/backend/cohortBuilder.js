/**
 * Cohort Builder — the "save weeks of work" engine.
 * Loads the matched per-patient dataset (pulled from Craft: genomics + clinical
 * from PanCancer, imaging membership from IDC), then lets the caller filter it any
 * way and returns cohort stats + real Kaplan-Meier survival + a log-rank p-value,
 * plus a CSV export. All computed here, in seconds, from real TCGA records.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));

const GENES = ["IDH1", "TP53", "ATRX", "EGFR", "PTEN"];
const BIT = { IDH1: 1, TP53: 2, ATRX: 4, EGFR: 8, PTEN: 16 };

function loadPatients() {
  const csv = readFileSync(join(__dirname, "data", "glioma_patients.csv"), "utf-8").trim().split("\n");
  const imaged = new Set(
    readFileSync(join(__dirname, "data", "glioma_imaged.txt"), "utf-8").trim().split(",").map((s) => s.trim())
  );
  const rows = csv.slice(1); // drop header
  return rows.map((line) => {
    const [barcode, cancer, mutbits, days, vital, age, grade, sex] = line.split(",");
    const mb = Number(mutbits);
    const muts = {};
    for (const g of GENES) muts[g] = (mb & BIT[g]) ? 1 : 0;
    return {
      barcode, cancer, muts,
      days: Number(days),
      dead: Number(vital),
      age: Number(age),
      grade,
      sex,
      imaged: imaged.has(barcode),
    };
  });
}

const PATIENTS = loadPatients();

export function builderMeta() {
  return {
    total: PATIENTS.length,
    genes: GENES,
    cancers: ["GBM", "LGG"],
    grades: ["G2", "G3", "NA"],
    sexes: ["M", "F"],
    imagedTotal: PATIENTS.filter((p) => p.imaged).length,
    ageRange: [Math.min(...PATIENTS.map((p) => p.age)), Math.max(...PATIENTS.map((p) => p.age))],
  };
}

function applyFilters(f = {}) {
  return PATIENTS.filter((p) => {
    if (f.cancer && f.cancer !== "all" && p.cancer !== f.cancer) return false;
    if (f.sex && f.sex !== "all" && p.sex !== f.sex) return false;
    if (f.grade && f.grade !== "all" && p.grade !== f.grade) return false;
    if (f.imaged === "yes" && !p.imaged) return false;
    if (f.ageMin != null && p.age < f.ageMin) return false;
    if (f.ageMax != null && p.age > f.ageMax) return false;
    // per-gene required status: {IDH1:'mut'|'wt'|'any', ...}
    for (const g of GENES) {
      const want = f.genes?.[g];
      if (want === "mut" && p.muts[g] !== 1) return false;
      if (want === "wt" && p.muts[g] !== 0) return false;
    }
    return true;
  });
}

// Kaplan-Meier product-limit estimator from raw per-patient survival
function kaplanMeier(list) {
  const pts = list.filter((p) => p.days > 0);
  const n0 = pts.length;
  const events = pts.filter((p) => p.dead === 1).length;
  const times = [...new Set(pts.filter((p) => p.dead === 1).map((p) => p.days))].sort((a, b) => a - b);
  let s = 1;
  const curve = [{ m: 0, s: 1 }];
  for (const t of times) {
    const atRisk = pts.filter((p) => p.days >= t).length;
    const d = pts.filter((p) => p.days === t && p.dead === 1).length;
    if (atRisk > 0 && d > 0) {
      s *= 1 - d / atRisk;
      curve.push({ m: +(t / 30.44).toFixed(2), s: +s.toFixed(4) });
    }
  }
  let median = null;
  for (const pt of curve) if (pt.s <= 0.5) { median = pt.m; break; }
  return { curve, median, n: n0, events };
}

// erfc approximation (Numerical Recipes) -> p-value for chi-square, 1 df
function erfc(x) {
  const z = Math.abs(x);
  const t = 1 / (1 + 0.5 * z);
  const r = t * Math.exp(-z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 +
    t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
  return x >= 0 ? r : 2 - r;
}

// Log-rank test between two groups (Mantel-Haenszel)
function logRank(A, B) {
  const all = [
    ...A.filter((p) => p.days > 0).map((p) => ({ t: p.days, e: p.dead, g: 0 })),
    ...B.filter((p) => p.days > 0).map((p) => ({ t: p.days, e: p.dead, g: 1 })),
  ];
  const times = [...new Set(all.filter((p) => p.e === 1).map((p) => p.t))].sort((a, b) => a - b);
  let O1 = 0, E1 = 0, V = 0;
  for (const t of times) {
    const atRisk = all.filter((p) => p.t >= t);
    const n = atRisk.length;
    const n1 = atRisk.filter((p) => p.g === 0).length;
    const d = all.filter((p) => p.t === t && p.e === 1).length;
    const d1 = all.filter((p) => p.t === t && p.e === 1 && p.g === 0).length;
    O1 += d1;
    E1 += (d * n1) / n;
    if (n > 1) V += d * (n1 / n) * (1 - n1 / n) * ((n - d) / (n - 1));
  }
  const chi2 = V > 0 ? Math.pow(O1 - E1, 2) / V : 0;
  const p = erfc(Math.sqrt(chi2 / 2));
  return { chi2: +chi2.toFixed(2), p };
}

export function buildCohort(filters = {}) {
  const stratifyBy = filters.stratifyBy && GENES.includes(filters.stratifyBy) ? filters.stratifyBy : "IDH1";
  const cohort = applyFilters(filters);

  const mut = cohort.filter((p) => p.muts[stratifyBy] === 1);
  const wt = cohort.filter((p) => p.muts[stratifyBy] === 0);

  const kmMut = kaplanMeier(mut);
  const kmWt = kaplanMeier(wt);
  const lr = mut.length && wt.length ? logRank(mut, wt) : { chi2: 0, p: 1 };

  return {
    stratifyBy,
    total: cohort.length,
    imaged: cohort.filter((p) => p.imaged).length,
    deaths: cohort.filter((p) => p.dead === 1).length,
    groups: {
      mut: { ...kmMut, label: `${stratifyBy} Mutant` },
      wt: { ...kmWt, label: `${stratifyBy} Wild-type` },
    },
    logRank: lr,
    // patient rows (cap for payload; export gives all)
    patients: cohort.slice(0, 60).map((p) => ({
      barcode: p.barcode,
      cancer: p.cancer,
      mutations: GENES.filter((g) => p.muts[g] === 1),
      survivalMo: +(p.days / 30.44).toFixed(1),
      status: p.dead ? "Deceased" : "Alive",
      age: p.age,
      grade: p.grade,
      sex: p.sex,
      imaged: p.imaged,
    })),
  };
}

export function exportCsv(filters = {}) {
  const cohort = applyFilters(filters);
  const header = "barcode,cancer,IDH1,TP53,ATRX,EGFR,PTEN,survival_months,vital_status,age,grade,sex,has_imaging";
  const lines = cohort.map((p) =>
    [
      p.barcode, p.cancer,
      p.muts.IDH1, p.muts.TP53, p.muts.ATRX, p.muts.EGFR, p.muts.PTEN,
      (p.days / 30.44).toFixed(1),
      p.dead ? "Deceased" : "Alive",
      p.age, p.grade, p.sex,
      p.imaged ? "yes" : "no",
    ].join(",")
  );
  return [header, ...lines].join("\n");
}
