"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { VERDICT_OPTIONS, modeLabel, type CheckFacets } from "@/lib/check-types";

/**
 * Interactive filter/search bar for the history page. It owns no data — it only
 * writes the filter state into the URL query string. The server component re-reads
 * those params and does the real (owner-scoped) filtering, so results reflect the
 * WHOLE result set, not just one client-side page.
 */
export default function HistoryControls({
  facets,
  filterActive,
}: {
  facets: CheckFacets;
  filterActive: boolean;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const sp = useSearchParams();

  // Write a set of params into the URL. Empty/null clears the key. Any filter change
  // resets pagination back to page 1.
  const apply = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(sp.toString());
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === "") next.delete(k);
      else next.set(k, v);
    }
    next.delete("page");
    router.replace(next.toString() ? `${pathname}?${next.toString()}` : pathname, {
      scroll: false,
    });
  };

  // --- debounced search box (local state so typing is smooth) ---
  const [search, setSearch] = useState(sp.get("search") ?? "");
  const debounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  // keep the box in sync if the URL is cleared elsewhere (e.g. "Clear filters")
  useEffect(() => {
    // Deliberately syncs the local search box to the URL when it's cleared elsewhere
    // (e.g. "Clear filters"); a controlled input needs this to reflect external changes.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSearch(sp.get("search") ?? "");
  }, [sp]);
  const onSearch = (v: string) => {
    setSearch(v);
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(() => apply({ search: v.trim() || null }), 350);
  };

  const verdict = sp.get("verdict");
  const country = sp.get("country") ?? "";
  const mode = sp.get("mode") ?? "";
  const from = sp.get("from") ?? "";
  const to = sp.get("to") ?? "";

  // Export the CURRENT filtered set (drop pagination params).
  const exportParams = new URLSearchParams(sp.toString());
  exportParams.delete("page");
  const exportHref = `${pathname}/export${exportParams.toString() ? `?${exportParams.toString()}` : ""}`;

  return (
    <div className="mt-6 flex flex-col gap-3">
      {/* row 1 — search + verdict chips + export */}
      <div className="flex flex-wrap items-center gap-2.5">
        {/* search */}
        <div className="relative min-w-[220px] flex-1">
          <span
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[13px]"
            style={{ color: "var(--muted)" }}
          >
            ⌕
          </span>
          <input
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            placeholder="Search product or consignee…"
            className="w-full rounded-lg py-2.5 pl-9 pr-3 text-[13px] outline-none"
            style={{ background: "var(--panel)", border: "1px solid var(--line-2)", color: "var(--text)" }}
          />
        </div>

        {/* verdict chips */}
        <div className="flex items-center gap-1.5">
          <Chip active={!verdict} color="var(--mono)" onClick={() => apply({ verdict: null })}>
            All
          </Chip>
          {VERDICT_OPTIONS.map((o) => (
            <Chip
              key={o.value}
              active={verdict === o.value}
              color={o.color}
              onClick={() => apply({ verdict: verdict === o.value ? null : o.value })}
            >
              {o.label}
            </Chip>
          ))}
        </div>

        {/* export */}
        <a
          href={exportHref}
          className="ml-auto inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-[12.5px] font-medium transition-colors"
          style={{ border: "1px solid var(--line-2)", color: "var(--mono)" }}
          title="Download the filtered checks as CSV"
        >
          ↓ Export CSV
        </a>
      </div>

      {/* row 2 — dropdowns + dates + clear */}
      <div className="flex flex-wrap items-center gap-2.5">
        <Select
          label="Destination"
          value={country}
          onChange={(v) => apply({ country: v || null })}
          options={facets.destinations.map((d) => [d, d])}
          allLabel="All destinations"
        />
        <Select
          label="Transport"
          value={mode}
          onChange={(v) => apply({ mode: v || null })}
          options={facets.modes.map((m) => [m, modeLabel(m)])}
          allLabel="All modes"
        />

        <div className="flex items-center gap-1.5">
          <span className="text-[11px] uppercase tracking-wider" style={{ color: "var(--muted)" }}>
            From
          </span>
          <DateInput value={from} onChange={(v) => apply({ from: v || null })} />
          <span className="text-[11px] uppercase tracking-wider" style={{ color: "var(--muted)" }}>
            to
          </span>
          <DateInput value={to} onChange={(v) => apply({ to: v || null })} />
        </div>

        {filterActive && (
          <button
            onClick={() => router.replace(pathname, { scroll: false })}
            className="rounded-lg px-3 py-2 text-[12.5px] font-medium transition-colors"
            style={{ border: "1px solid var(--line-2)", color: "var(--warn)" }}
          >
            ✕ Clear filters
          </button>
        )}
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- pieces --- */
function Chip({
  active,
  color,
  onClick,
  children,
}: {
  active: boolean;
  color: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className="rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors"
      style={{
        color: active ? "var(--on-accent)" : color,
        background: active ? color : "transparent",
        border: `1px solid ${active ? color : "var(--line-2)"}`,
      }}
    >
      {children}
    </button>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
  allLabel,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: string[][];
  allLabel: string;
}) {
  return (
    <label className="flex items-center gap-1.5">
      <span className="text-[11px] uppercase tracking-wider" style={{ color: "var(--muted)" }}>
        {label}
      </span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg px-2.5 py-2 text-[12.5px] outline-none"
        style={{ background: "var(--panel)", border: "1px solid var(--line-2)", color: "var(--text)" }}
      >
        <option value="">{allLabel}</option>
        {options.map(([v, l]) => (
          <option key={v} value={v} style={{ background: "var(--panel)" }}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );
}

function DateInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <input
      type="date"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-lg px-2.5 py-1.5 text-[12.5px] outline-none"
      style={{ background: "var(--panel)", border: "1px solid var(--line-2)", color: "var(--text)", colorScheme: "dark" }}
    />
  );
}
