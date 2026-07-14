/**
 * Shared types + display helpers for persisted compliance checks. Pure — safe to
 * import from both server components and client components (no runtime deps).
 */

export type CheckSummary = {
  id: number;
  ts: string | null;
  product_desc: string | null;
  origin: string | null;
  destination: string | null;
  transport_mode: string | null;
  consignee: string | null;
  verdict: string | null;
  fired_rule: string | null;
  hts_code: string | null;
  landed_cost: number | null;
};

export type CheckFacets = { destinations: string[]; modes: string[] };

export type ChecksResponse = {
  ok: boolean; // false when the backend could not be reached
  total: number; // grand total of ALL the user's checks (unfiltered)
  filtered_total: number; // count matching the active filters — drives pagination
  stats: Record<string, number>; // verdict counts across ALL checks (unfiltered)
  items: CheckSummary[];
  facets: CheckFacets; // distinct destinations / modes for the dropdowns
};

/** The three verdicts, in display order, with their reserved colors — used by the
 *  history filter chips and anywhere a verdict option list is needed. */
export const VERDICT_OPTIONS: { value: string; label: string; color: string }[] = [
  { value: "APPROVE", label: "Approved", color: "var(--ok)" },
  { value: "BLOCK", label: "Blocked", color: "var(--danger)" },
  { value: "ESCALATE_TO_HUMAN", label: "Escalated", color: "var(--warn)" },
];

/** Human label for a transport mode (values are lowercased in the store). */
export const modeLabel = (m?: string | null) =>
  m ? m.charAt(0).toUpperCase() + m.slice(1) : "—";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type CheckDetail = CheckSummary & { result: any };

export type SaveResult = { id: number } | { error: string };

/** Verdict → label + color + mark, matching the Industry "instrument marking"
 *  language: every state carries a mark (✓ △ ✕) so a ruling never depends on
 *  colour alone. Approved is the muted OKLCH green (--ok), distinct from the
 *  steel-blue brand accent. */
export function verdictMeta(v?: string | null): { label: string; color: string; mark: string } {
  switch (v) {
    case "APPROVE":
      return { label: "APPROVED", color: "var(--ok)", mark: "✓" };
    case "BLOCK":
      return { label: "BLOCKED", color: "var(--danger)", mark: "✕" };
    case "ESCALATE_TO_HUMAN":
      return { label: "ESCALATED", color: "var(--warn)", mark: "△" };
    default:
      return { label: v ?? "—", color: "var(--muted)", mark: "" };
  }
}

export const money = (n?: number | null) =>
  n == null
    ? "—"
    : `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** Compact, locale-stable date like "12 Jul 2026, 14:03". */
export function fmtDate(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function relativeTime(iso?: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const secs = Math.round((Date.now() - then) / 1000);
  if (secs < 60) return "just now";
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.round(hrs / 24);
  if (days < 30) return `${days}d ago`;
  return fmtDate(iso);
}
