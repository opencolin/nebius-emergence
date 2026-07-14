import Link from "next/link";
import { listChecks } from "@/lib/checks";
import { verdictMeta, money, fmtDate, relativeTime, modeLabel } from "@/lib/check-types";
import HistoryControls from "@/components/history-controls";

export const dynamic = "force-dynamic";

const PAGE_SIZE = 10;

// grid template shared by the header row and every data row (desktop)
const COLS =
  "md:grid-cols-[minmax(0,1.7fr)_120px_92px_minmax(0,1.2fr)_112px_110px_150px]";

type SP = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export default async function HistoryPage({
  searchParams,
}: {
  searchParams: Promise<SP>;
}) {
  const sp = await searchParams;

  const verdict = one(sp.verdict);
  const search = one(sp.search);
  const country = one(sp.country);
  const mode = one(sp.mode);
  const from = one(sp.from);
  const to = one(sp.to);
  const sort = one(sp.sort) ?? "date";
  const order = one(sp.order) === "asc" ? "asc" : "desc";
  const page = Math.max(1, parseInt(one(sp.page) ?? "1", 10) || 1);
  const offset = (page - 1) * PAGE_SIZE;

  const filterActive = Boolean(verdict || search || country || mode || from || to);

  const { items, total, filtered_total, ok, facets } = await listChecks({
    limit: PAGE_SIZE,
    offset,
    verdict,
    search,
    country,
    mode,
    dateFrom: from,
    dateTo: to,
    sort,
    order,
  });

  const totalPages = Math.max(1, Math.ceil(filtered_total / PAGE_SIZE));

  // Build a query string off the CURRENT params with overrides applied.
  const qs = (over: Record<string, string | number | null>) => {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(sp)) {
      const val = one(v);
      if (val != null && val !== "") p.set(k, val);
    }
    for (const [k, v] of Object.entries(over)) {
      if (v === null || v === "") p.delete(k);
      else p.set(k, String(v));
    }
    const s = p.toString();
    return s ? `?${s}` : "";
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-7xl px-6 py-7">
        {/* ---------------- header ---------------- */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="mb-1 text-[11px] font-mono uppercase tracking-[0.24em]" style={{ color: "var(--muted)" }}>
              Audit trail
            </div>
            <h1 className="text-[24px] font-bold tracking-tight" style={{ color: "var(--text)" }}>
              Compliance History
            </h1>
            <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
              {total > 0
                ? `${total} compliance ${total === 1 ? "check" : "checks"} on record${
                    filterActive ? ` · ${filtered_total} match your filters` : ""
                  }.`
                : "No checks yet."}
            </p>
          </div>
          <Link
            href="/app/check"
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-[13px] font-semibold transition-transform hover:scale-[1.02]"
            style={{ background: "var(--accent)", color: "var(--on-accent)" }}
          >
            <span className="leading-none">✚</span> New Check
          </Link>
        </div>

        {!ok && (
          <div
            className="mt-6 rounded-lg px-4 py-3 text-[12.5px] font-mono"
            style={{ border: "1px solid var(--line-2)", background: "rgba(255,182,77,0.05)", color: "var(--warn)" }}
          >
            ⚠ Couldn&apos;t reach the compliance API. Start the backend (uvicorn on :8000) and refresh.
          </div>
        )}

        {/* ---------------- empty: no checks at all ---------------- */}
        {total === 0 ? (
          <div
            className="mt-7 flex flex-col items-center rounded-2xl px-6 py-14 text-center"
            style={{ border: "1px dashed var(--line-2)", background: "var(--panel)" }}
          >
            <div
              className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl text-2xl"
              style={{ border: "1px solid var(--accent)", color: "var(--accent)", background: "rgba(89, 128, 166,0.05)" }}
            >
              ≡
            </div>
            <h3 className="text-[18px] font-semibold" style={{ color: "var(--text)" }}>
              No history yet
            </h3>
            <p className="mt-2 max-w-md text-[13.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
              Run a compliance check and it will appear here, with its verdict and full audit trail.
            </p>
            <Link
              href="/app/check"
              className="mt-6 inline-flex items-center gap-2 rounded-lg px-5 py-3 text-[14px] font-semibold transition-transform hover:scale-[1.02]"
              style={{ background: "var(--accent)", color: "var(--on-accent)" }}
            >
              Run your first compliance check →
            </Link>
          </div>
        ) : (
          <>
            {/* ---------------- filters + search ---------------- */}
            <HistoryControls facets={facets} filterActive={filterActive} />

            {/* ---------------- no results for filters ---------------- */}
            {filtered_total === 0 ? (
              <div
                className="mt-6 flex flex-col items-center rounded-2xl px-6 py-14 text-center"
                style={{ border: "1px dashed var(--line-2)", background: "var(--panel)" }}
              >
                <div
                  className="mb-4 flex h-14 w-14 items-center justify-center rounded-xl text-2xl"
                  style={{ border: "1px solid var(--warn)", color: "var(--warn)", background: "rgba(255,182,77,0.05)" }}
                >
                  ⌕
                </div>
                <h3 className="text-[18px] font-semibold" style={{ color: "var(--text)" }}>
                  No checks match these filters
                </h3>
                <p className="mt-2 max-w-md text-[13.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
                  Try a different search term, verdict, destination, or date range.
                </p>
                <Link
                  href="/app/history"
                  className="mt-6 inline-flex items-center gap-2 rounded-lg px-5 py-3 text-[13.5px] font-semibold"
                  style={{ border: "1px solid var(--line-2)", color: "var(--warn)" }}
                >
                  ✕ Clear all filters
                </Link>
              </div>
            ) : (
              <>
                {/* ---------------- table ---------------- */}
                <div
                  className="mt-6 overflow-hidden rounded-xl"
                  style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
                >
                  {/* header row (sortable: Verdict, Date) */}
                  <div
                    className={`hidden ${COLS} gap-4 border-b px-4 py-2.5 text-[10.5px] font-mono uppercase tracking-[0.12em] md:grid`}
                    style={{ borderColor: "var(--line)", color: "var(--muted)" }}
                  >
                    <span>Product</span>
                    <span>Route</span>
                    <span>Transport</span>
                    <span>Consignee</span>
                    <SortHeader label="Verdict" col="verdict" sort={sort} order={order} qs={qs} />
                    <span className="text-right">Landed</span>
                    <SortHeader label="Date" col="date" sort={sort} order={order} qs={qs} align="right" />
                  </div>

                  {items.map((c) => {
                    const meta = verdictMeta(c.verdict);
                    const route = c.origin && c.destination ? `${c.origin} → ${c.destination}` : "—";
                    return (
                      <Link
                        key={c.id}
                        href={`/app/history/${c.id}`}
                        className={`grid grid-cols-1 gap-x-4 gap-y-1 border-b px-4 py-3 text-[13px] transition-colors last:border-b-0 hover:bg-[rgba(255,255,255,0.02)] ${COLS} md:items-center`}
                        style={{ borderColor: "var(--line)" }}
                      >
                        {/* product */}
                        <div className="min-w-0">
                          <div className="truncate font-medium" style={{ color: "var(--text)" }}>
                            {c.product_desc || "Untitled shipment"}
                          </div>
                          <div className="truncate font-mono text-[11px]" style={{ color: "var(--muted)" }}>
                            {c.hts_code ? `HTS ${c.hts_code}` : "—"}
                          </div>
                        </div>
                        {/* route */}
                        <div className="truncate font-mono text-[12px]" style={{ color: "var(--mono)" }}>
                          {route}
                        </div>
                        {/* transport */}
                        <div className="font-mono text-[12px]" style={{ color: "var(--mono)" }}>
                          {modeLabel(c.transport_mode)}
                        </div>
                        {/* consignee */}
                        <div className="truncate text-[12.5px]" style={{ color: "var(--text)" }}>
                          {c.consignee || "—"}
                        </div>
                        {/* verdict */}
                        <div>
                          <span
                            className="inline-block rounded px-2 py-0.5 text-[10.5px] font-bold tracking-wide"
                            style={{ color: meta.color, border: `1px solid ${meta.color}`, background: `color-mix(in srgb, ${meta.color} 8%, transparent)` }}
                          >
                            {meta.label}
                          </span>
                        </div>
                        {/* landed */}
                        <div className="font-mono text-[12px] md:text-right" style={{ color: "var(--text)" }}>
                          {money(c.landed_cost)}
                        </div>
                        {/* date */}
                        <div className="font-mono text-[11px] md:text-right" title={relativeTime(c.ts)} style={{ color: "var(--muted)" }}>
                          {fmtDate(c.ts)}
                        </div>
                      </Link>
                    );
                  })}
                </div>

                {/* ---------------- pagination ---------------- */}
                <div className="mt-4 flex items-center justify-between text-[12.5px]">
                  <span style={{ color: "var(--muted)" }}>
                    Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, filtered_total)} of {filtered_total}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <PageLink disabled={page <= 1} href={qs({ page: page - 1 })}>
                      ← Prev
                    </PageLink>
                    <span className="px-2 font-mono" style={{ color: "var(--mono)" }}>
                      {page} / {totalPages}
                    </span>
                    <PageLink disabled={page >= totalPages} href={qs({ page: page + 1 })}>
                      Next →
                    </PageLink>
                  </div>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- pieces --- */
function SortHeader({
  label,
  col,
  sort,
  order,
  qs,
  align,
}: {
  label: string;
  col: string;
  sort: string;
  order: string;
  qs: (over: Record<string, string | number | null>) => string;
  align?: "right";
}) {
  const active = sort === col;
  // clicking an active column flips direction; a new column defaults to desc
  const nextOrder = active && order === "desc" ? "asc" : "desc";
  const arrow = active ? (order === "desc" ? "▼" : "▲") : "";
  return (
    <Link
      href={qs({ sort: col, order: nextOrder, page: null })}
      className={`inline-flex items-center gap-1 transition-colors hover:text-[var(--text)] ${align === "right" ? "justify-end" : ""}`}
      style={{ color: active ? "var(--text)" : "var(--muted)" }}
    >
      {label}
      <span className="text-[9px]">{arrow}</span>
    </Link>
  );
}

function PageLink({
  disabled,
  href,
  children,
}: {
  disabled: boolean;
  href: string;
  children: React.ReactNode;
}) {
  if (disabled) {
    return (
      <span
        className="cursor-not-allowed rounded-md px-3 py-1.5 opacity-40"
        style={{ border: "1px solid var(--line-2)", color: "var(--muted)" }}
      >
        {children}
      </span>
    );
  }
  return (
    <Link
      href={href}
      className="rounded-md px-3 py-1.5 transition-colors hover:bg-[rgba(255,255,255,0.03)]"
      style={{ border: "1px solid var(--line-2)", color: "var(--text)" }}
    >
      {children}
    </Link>
  );
}
