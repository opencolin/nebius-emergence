"use client";

import { useState } from "react";
import Link from "next/link";
import { deleteProduct } from "@/lib/settings-actions";
import type { SavedProduct } from "@/lib/user-settings";

type Battery = {
  present?: boolean;
  chemistry?: string | null;
  config?: string | null;
  wh_total?: number | null;
  soc_pct?: number | null;
};

function summary(p: SavedProduct): string {
  const prof = p.profile as Record<string, unknown>;
  const bat = (prof.battery ?? {}) as Battery;
  const bits: string[] = [];
  if (bat.present) {
    const b = [bat.chemistry, bat.config, bat.wh_total != null ? `${bat.wh_total} Wh` : null, bat.soc_pct != null ? `SOC ${bat.soc_pct}%` : null].filter(Boolean);
    if (b.length) bits.push(b.join(" · "));
  }
  const origin = prof.origin as string | undefined;
  const dest = prof.destination as string | undefined;
  const mode = prof.transport_mode as string | undefined;
  if (origin && dest) bits.push(`${origin} → ${dest}${mode ? ` · ${mode}` : ""}`);
  return bits.join("  ·  ") || "No battery details";
}

export default function SavedProductsList({ initial }: { initial: SavedProduct[] }) {
  const [items, setItems] = useState<SavedProduct[]>(initial);
  const [busy, setBusy] = useState<string | null>(null);

  const remove = async (id: string) => {
    setBusy(id);
    const res = await deleteProduct(id);
    if (res.ok) setItems((cur) => cur.filter((p) => p.id !== id));
    setBusy(null);
  };

  if (items.length === 0) {
    return (
      <div
        className="rounded-xl px-5 py-8 text-center"
        style={{ border: "1px dashed var(--line-2)", background: "var(--panel)" }}
      >
        <p className="text-[13.5px]" style={{ color: "var(--muted)" }}>
          No saved products yet. On the{" "}
          <Link href="/app/check" style={{ color: "var(--accent)" }}>
            New Check
          </Link>{" "}
          page, fill in a product and hit <span style={{ color: "var(--text)" }}>★ Save for reuse</span>.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2.5">
      {items.map((p) => (
        <div
          key={p.id}
          className="flex flex-wrap items-center gap-4 rounded-xl px-4 py-3"
          style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
        >
          <div className="min-w-0 flex-1">
            <div className="truncate text-[14px] font-medium" style={{ color: "var(--text)" }}>
              {p.name}
            </div>
            <div className="truncate font-mono text-[11.5px]" style={{ color: "var(--muted)" }}>
              {summary(p)}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href={`/app/check?saved=${encodeURIComponent(p.id)}`}
              className="rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition-colors"
              style={{ border: "1px solid var(--accent)", color: "var(--accent)" }}
            >
              Use in new check →
            </Link>
            <button
              onClick={() => remove(p.id)}
              disabled={busy === p.id}
              className="rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition-colors"
              style={{ border: "1px solid var(--line-2)", color: "var(--danger)", opacity: busy === p.id ? 0.5 : 1 }}
              title="Delete this saved product"
            >
              {busy === p.id ? "…" : "Delete"}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
