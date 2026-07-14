import Link from "next/link";
import { currentUser } from "@clerk/nextjs/server";
import { clerkEnabled } from "@/lib/auth";
import { listChecks } from "@/lib/checks";
import {
  verdictMeta,
  money,
  relativeTime,
  fmtDate,
  type CheckSummary,
} from "@/lib/check-types";

export const dynamic = "force-dynamic"; // always reflect the latest saved checks

export default async function DashboardPage() {
  const [user, data] = await Promise.all([
    clerkEnabled ? currentUser().catch(() => null) : Promise.resolve(null),
    listChecks({ limit: 8 }),
  ]);

  const firstName =
    user?.firstName?.trim() ||
    user?.username?.trim() ||
    user?.emailAddresses?.[0]?.emailAddress?.split("@")[0] ||
    "there";

  const { total, stats, items, ok } = data;
  const hasChecks = total > 0;

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-6 py-7">
        {/* ---------------- header ---------------- */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div
              className="mb-1 text-[11px] font-mono uppercase tracking-[0.24em]"
              style={{ color: "var(--muted)" }}
            >
              Mission control
            </div>
            <h1 className="text-[26px] font-bold tracking-tight" style={{ color: "var(--text)" }}>
              Welcome back, <span style={{ color: "var(--accent)" }}>{firstName}</span>
            </h1>
            <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
              {hasChecks
                ? `You've run ${total} compliance ${total === 1 ? "check" : "checks"}. Everything is verified and sealed behind the policy gate.`
                : "Run your first compliance check to see verdicts, duty, and screening — streamed and sealed."}
            </p>
          </div>

          <Link
            href="/app/check"
            className="inline-flex items-center gap-2 rounded-lg px-5 py-3 text-[14px] font-semibold transition-transform hover:scale-[1.02]"
            style={{ background: "var(--accent)", color: "var(--on-accent)", boxShadow: "0 0 24px rgba(89, 128, 166,0.28)" }}
          >
            <span className="text-[15px] leading-none">✚</span> New Compliance Check
          </Link>
        </div>

        {!ok && (
          <div
            className="mt-6 rounded-lg px-4 py-3 text-[12.5px] font-mono"
            style={{ border: "1px solid var(--line-2)", background: "rgba(255,182,77,0.05)", color: "var(--warn)" }}
          >
            ⚠ Couldn&apos;t reach the compliance API — showing an empty view. Start the backend
            (uvicorn on :8000) and refresh.
          </div>
        )}

        {/* ---------------- stats OR empty state ---------------- */}
        {hasChecks ? (
          <div className="mt-7 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Total checks" value={total} color="var(--text)" accent="var(--line-2)" icon="≡" />
            <StatCard label="Approved" value={stats.APPROVE ?? 0} color="var(--ok)" accent="var(--ok)" icon="✓" />
            <StatCard label="Escalated" value={stats.ESCALATE_TO_HUMAN ?? 0} color="var(--warn)" accent="var(--warn)" icon="△" />
            <StatCard label="Blocked" value={stats.BLOCK ?? 0} color="var(--danger)" accent="var(--danger)" icon="✕" />
          </div>
        ) : (
          <EmptyState />
        )}

        {/* ---------------- recent checks ---------------- */}
        {hasChecks && (
          <section className="mt-8">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[13px] font-semibold uppercase tracking-[0.18em]" style={{ color: "var(--muted)" }}>
                Recent checks
              </h2>
              <Link href="/app/history" className="text-[12px] font-medium" style={{ color: "var(--accent)" }}>
                View all →
              </Link>
            </div>
            <div className="blueprint overflow-hidden rounded-xl" style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}>
              {/* header row */}
              <div
                className="hidden grid-cols-[minmax(0,2.2fr)_minmax(0,1.6fr)_110px_120px_120px] gap-4 border-b px-4 py-2.5 text-[10.5px] font-mono uppercase tracking-[0.12em] md:grid"
                style={{ borderColor: "var(--line)", color: "var(--muted)" }}
              >
                <span>Product</span>
                <span>Route</span>
                <span>Verdict</span>
                <span className="text-right">Landed</span>
                <span className="text-right">When</span>
              </div>
              {items.map((c) => (
                <RecentRow key={c.id} c={c} />
              ))}
            </div>
          </section>
        )}

        {/* ---------------- quick actions ---------------- */}
        <section className="mt-8">
          <h2 className="mb-3 text-[13px] font-semibold uppercase tracking-[0.18em]" style={{ color: "var(--muted)" }}>
            Quick actions
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <ActionCard
              href="/app/check"
              icon="✚"
              title="New Compliance Check"
              body="Classify, screen, and get a sealed verdict — streamed line by line."
              color="var(--accent)"
            />
            <ActionCard
              href="/app/feasibility"
              icon="▦"
              title="Feasibility Matrix"
              body="Compare routes and carriers at a glance before you commit to a shipment."
              color="var(--cyan)"
            />
          </div>
        </section>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- pieces --- */
function StatCard({
  label,
  value,
  color,
  accent,
  icon,
}: {
  label: string;
  value: number;
  color: string;
  accent: string;
  icon: string;
}) {
  return (
    <div
      className="blueprint relative overflow-hidden rounded-xl px-5 py-4"
      style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
    >
      <div
        className="absolute left-0 top-0 h-full w-[3px]"
        style={{ background: accent, opacity: accent === "var(--line-2)" ? 0.4 : 0.8 }}
      />
      <div className="flex items-center justify-between">
        <span className="text-[11px] uppercase tracking-[0.14em]" style={{ color: "var(--muted)" }}>
          {label}
        </span>
        <span className="text-[13px]" style={{ color: accent, opacity: 0.85 }}>
          {icon}
        </span>
      </div>
      <div className="mt-2 text-[34px] font-bold leading-none tabular-nums" style={{ color }}>
        {value}
      </div>
    </div>
  );
}

function RecentRow({ c }: { c: CheckSummary }) {
  const meta = verdictMeta(c.verdict);
  const route =
    c.origin && c.destination
      ? `${c.origin} → ${c.destination}${c.transport_mode ? ` · ${c.transport_mode}` : ""}`
      : "—";
  return (
    <Link
      href={`/app/history/${c.id}`}
      className="grid grid-cols-1 gap-x-4 gap-y-1 border-b px-4 py-3 text-[13px] transition-colors last:border-b-0 hover:bg-[rgba(255,255,255,0.02)] md:grid-cols-[minmax(0,2.2fr)_minmax(0,1.6fr)_110px_120px_120px] md:items-center"
      style={{ borderColor: "var(--line)" }}
    >
      <div className="min-w-0">
        <div className="truncate font-medium" style={{ color: "var(--text)" }}>
          {c.product_desc || "Untitled shipment"}
        </div>
        <div className="truncate font-mono text-[11px]" style={{ color: "var(--muted)" }}>
          {c.hts_code ? `HTS ${c.hts_code}` : "—"}
          {c.consignee ? ` · ${c.consignee}` : ""}
        </div>
      </div>
      <div className="truncate font-mono text-[12px]" style={{ color: "var(--mono)" }}>
        {route}
      </div>
      <div>
        <span
          className="inline-block rounded px-2 py-0.5 text-[10.5px] font-bold tracking-wide"
          style={{ color: meta.color, border: `1px solid ${meta.color}`, background: `color-mix(in srgb, ${meta.color} 10%, transparent)` }}
        >
          {meta.mark} {meta.label}
        </span>
      </div>
      <div className="font-mono text-[12px] md:text-right" style={{ color: "var(--text)" }}>
        {money(c.landed_cost)}
      </div>
      <div className="font-mono text-[11px] md:text-right" title={fmtDate(c.ts)} style={{ color: "var(--muted)" }}>
        {relativeTime(c.ts)}
      </div>
    </Link>
  );
}

function EmptyState() {
  return (
    <div
      className="mt-7 flex flex-col items-center rounded-2xl px-6 py-14 text-center"
      style={{ border: "1px dashed var(--line-2)", background: "var(--panel)" }}
    >
      <div
        className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl text-2xl"
        style={{ border: "1px solid var(--accent)", color: "var(--accent)", background: "rgba(89, 128, 166,0.05)" }}
      >
        ✚
      </div>
      <h3 className="text-[18px] font-semibold" style={{ color: "var(--text)" }}>
        No compliance checks yet
      </h3>
      <p className="mt-2 max-w-md text-[13.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
        When you run a check, ClearPath classifies the product, screens the consignee,
        computes duty, and seals a verdict behind the deterministic policy gate. Your
        stats and history will fill in here.
      </p>
      <Link
        href="/app/check"
        className="mt-6 inline-flex items-center gap-2 rounded-lg px-5 py-3 text-[14px] font-semibold transition-transform hover:scale-[1.02]"
        style={{ background: "var(--accent)", color: "var(--on-accent)" }}
      >
        Run your first compliance check →
      </Link>
    </div>
  );
}

function ActionCard({
  href,
  icon,
  title,
  body,
  color,
}: {
  href: string;
  icon: string;
  title: string;
  body: string;
  color: string;
}) {
  return (
    <Link
      href={href}
      className="blueprint group relative overflow-hidden rounded-xl p-5 transition-all hover:-translate-y-0.5"
      style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
    >
      <div
        className="absolute -right-8 -top-8 h-24 w-24 rounded-full blur-2xl opacity-0 transition-opacity duration-500 group-hover:opacity-25"
        style={{ background: color }}
      />
      <div className="flex items-start gap-4">
        <div
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-lg"
          style={{ border: `1px solid ${color}`, color, background: "rgba(255,255,255,0.02)" }}
        >
          {icon}
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-[15px] font-semibold" style={{ color: "var(--text)" }}>
            {title}
            <span className="transition-transform group-hover:translate-x-0.5" style={{ color }}>
              →
            </span>
          </div>
          <p className="mt-1 text-[13px] leading-relaxed" style={{ color: "var(--muted)" }}>
            {body}
          </p>
        </div>
      </div>
    </Link>
  );
}
