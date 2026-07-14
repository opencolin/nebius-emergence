import Link from "next/link";
import { notFound } from "next/navigation";
import { getCheck } from "@/lib/checks";
import { verdictMeta, money, fmtDate } from "@/lib/check-types";

export const dynamic = "force-dynamic";

const STAGE: Record<string, { label: string; color: string }> = {
  plan: { label: "PLAN", color: "var(--cyan)" },
  classify: { label: "CLASSIFY", color: "var(--violet)" },
  dangerous_goods: { label: "DG", color: "var(--warn)" },
  duty: { label: "DUTY", color: "var(--blue)" },
  screening: { label: "SCREEN", color: "#a65b86" },
  verify: { label: "VERIFY", color: "var(--ok)" },
  policy_gate: { label: "GATE", color: "var(--text)" },
};

type AuditEvent = { seq: number; stage: string; actor: string; event: string; citation: string | null };

export default async function CheckDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const numId = Number(id);
  if (!Number.isFinite(numId)) notFound();

  const detail = await getCheck(numId);
  if (!detail) {
    // Missing, not yours, or backend unreachable — don't leak which.
    return (
      <div className="mx-auto max-w-2xl px-6 py-16 text-center">
        <h1 className="text-[20px] font-semibold" style={{ color: "var(--text)" }}>
          Check not available
        </h1>
        <p className="mt-2 text-[13.5px]" style={{ color: "var(--muted)" }}>
          This check doesn&apos;t exist, isn&apos;t yours, or the API is unreachable.
        </p>
        <Link href="/app/history" className="mt-6 inline-block text-[13px] font-medium" style={{ color: "var(--accent)" }}>
          ← Back to history
        </Link>
      </div>
    );
  }

  const pkg = detail.result ?? {};
  const profile = pkg.profile ?? {};
  const classification = pkg.classification ?? null;
  const dg = pkg.dg ?? null;
  const duty = pkg.duty ?? null;
  const scr = pkg.screening ?? null;
  const audit: AuditEvent[] = Array.isArray(pkg.audit) ? pkg.audit : [];
  const meta = verdictMeta(detail.verdict);

  const val: number | null = profile.value_usd ?? null;
  const dutyRows =
    duty && val != null
      ? (() => {
          const dutyAmt = (val * (duty.duty_pct ?? 0)) / 100;
          const vatAmt = ((val + dutyAmt) * (duty.vat_pct ?? 0)) / 100;
          return [
            { k: "Customs value", v: money(val) },
            { k: `Duty @ ${duty.duty_pct ?? 0}%`, v: money(dutyAmt) },
            { k: `VAT @ ${duty.vat_pct ?? 0}%`, v: money(vatAmt) },
            { k: "Landed total", v: money(val + dutyAmt + vatAmt), total: true },
          ];
        })()
      : [];

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl px-6 py-7">
        {/* breadcrumb + reopen */}
        <div className="mb-5 flex items-center justify-between">
          <Link href="/app/history" className="text-[12px] font-medium" style={{ color: "var(--muted)" }}>
            ← History
          </Link>
          <Link href="/app/check" className="text-[12px] font-medium" style={{ color: "var(--accent)" }}>
            Run a new check →
          </Link>
        </div>

        {/* verdict header */}
        <div
          className="flex flex-wrap items-center justify-between gap-4 rounded-xl px-5 py-5"
          style={{ border: `1px solid ${meta.color}`, background: `color-mix(in srgb, ${meta.color} 8%, var(--panel))` }}
        >
          <div className="min-w-0">
            <div className="text-[11px] font-mono uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>
              Check #{detail.id} · {fmtDate(detail.ts)}
            </div>
            <div className="mt-1 truncate text-[20px] font-bold" style={{ color: "var(--text)" }}>
              {profile.description || detail.product_desc || "Untitled shipment"}
            </div>
          </div>
          <div className="text-right">
            <div className="text-[28px] font-bold leading-none" style={{ color: meta.color }}>
              {meta.label}
            </div>
            {detail.fired_rule && (
              <div className="mt-1 font-mono text-[11px]" style={{ color: meta.color }}>
                {detail.fired_rule}
              </div>
            )}
          </div>
        </div>

        <div className="mt-5 grid gap-4 lg:grid-cols-[1fr_1.15fr]">
          {/* left: facts */}
          <div className="flex flex-col gap-4">
            <Panel title="Shipment">
              <KV k="Route" v={profile.origin && profile.destination ? `${profile.origin} → ${profile.destination} · ${profile.transport_mode ?? ""}` : "—"} />
              <KV k="Consignee" v={profile.consignee ?? detail.consignee ?? "—"} />
              <KV k="Value" v={money(profile.value_usd)} />
              {profile.battery?.present && (
                <KV
                  k="Battery"
                  v={`${profile.battery.chemistry ?? "?"} · ${profile.battery.config ?? "?"} · ${profile.battery.wh_total ?? "?"} Wh · SOC ${profile.battery.soc_pct ?? "?"}%`}
                />
              )}
            </Panel>

            {classification && (
              <Panel title="Classification">
                <div className="flex items-center gap-2">
                  <span className="rounded px-2 py-0.5 font-mono text-[12px]" style={{ border: "1px solid var(--line-2)", color: "var(--violet)", background: "var(--panel-2)" }}>
                    HTS {classification.code}
                  </span>
                  <span className="text-[12px]" style={{ color: "var(--muted)" }}>
                    confidence {(classification.confidence * 100).toFixed(0)}%
                  </span>
                </div>
              </Panel>
            )}

            {dg && (
              <Panel title="Dangerous goods">
                {dg.regulated ? (
                  <div className="grid grid-cols-2 gap-y-1 text-[12px]">
                    <KVInline k="UN" v={dg.un ?? "—"} />
                    <KVInline k="Packing" v={dg.pi ?? "—"} />
                    <KVInline k="Section" v={dg.section ?? "—"} />
                    <KVInline k="Regulated" v="yes" color="var(--warn)" />
                  </div>
                ) : (
                  <div className="text-[12px]" style={{ color: "var(--accent)" }}>not regulated</div>
                )}
              </Panel>
            )}

            {dutyRows.length > 0 && (
              <Panel title="Duty & VAT">
                <div className="font-mono text-[12px]">
                  {dutyRows.map((r, i) => (
                    <div
                      key={i}
                      className={`flex items-baseline justify-between py-[2px] ${r.total ? "mt-1 border-t pt-1" : ""}`}
                      style={{ borderColor: "var(--line)" }}
                    >
                      <span style={{ color: "var(--muted)" }}>{r.k}</span>
                      <span style={{ color: r.total ? "var(--text)" : "var(--mono)" }}>{r.v}</span>
                    </div>
                  ))}
                </div>
              </Panel>
            )}

            {scr && (
              <Panel title="Restricted-party screening">
                {scr.hit ? (
                  <div className="text-[12px]" style={{ color: "var(--warn)" }}>
                    ⚠ MATCH — {scr.matched_entity} {scr.source ? `(${scr.source})` : ""}
                  </div>
                ) : scr.screened === false ? (
                  <div className="text-[12px]" style={{ color: "var(--warn)" }}>screening incomplete — {scr.error}</div>
                ) : (
                  <div className="text-[12px]" style={{ color: "var(--accent)" }}>✓ no match — cleared against live trade.gov CSL</div>
                )}
              </Panel>
            )}
          </div>

          {/* right: sealed audit trail */}
          <Panel title={`Audit trail · ${audit.length} events`}>
            <div className="font-mono text-[12px] leading-[1.5]">
              {audit.length === 0 && <div style={{ color: "var(--muted)" }}>No audit events recorded.</div>}
              {audit.map((e, i) => {
                const s = STAGE[e.stage] ?? { label: e.stage.toUpperCase(), color: "var(--muted)" };
                const isEngine = e.actor.startsWith("engine/");
                return (
                  <div key={i} className="flex items-start gap-2 py-[3px]">
                    <span
                      className="shrink-0 rounded px-1.5 py-[1px] text-[10px] font-semibold"
                      style={{ color: s.color, border: `1px solid ${s.color}`, opacity: 0.9 }}
                    >
                      {s.label}
                    </span>
                    <div className="min-w-0">
                      <span className="mr-2" style={{ color: isEngine ? "var(--blue)" : "var(--mono)" }}>{e.actor}</span>
                      <span style={{ color: "var(--text)" }}>{e.event}</span>
                      {e.citation && (
                        <span className="ml-2 rounded px-1.5 py-[1px] text-[10px]" style={{ color: "var(--muted)", border: "1px solid var(--line-2)" }}>
                          🔗 {e.citation}
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- pieces --- */
function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl" style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}>
      <div className="border-b px-4 py-2 text-[10.5px] font-mono uppercase tracking-[0.16em]" style={{ borderColor: "var(--line)", color: "var(--muted)" }}>
        {title}
      </div>
      <div className="px-4 py-3">{children}</div>
    </div>
  );
}

function KV({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3 border-b py-[4px] text-[12px] last:border-b-0" style={{ borderColor: "var(--line)" }}>
      <span style={{ color: "var(--muted)" }}>{k}</span>
      <span className="text-right font-mono" style={{ color: "var(--text)" }}>{v}</span>
    </div>
  );
}

function KVInline({ k, v, color }: { k: string; v: string; color?: string }) {
  return (
    <div>
      <span style={{ color: "var(--muted)" }}>{k}: </span>
      <span className="font-mono" style={{ color: color ?? "var(--text)" }}>{v}</span>
    </div>
  );
}
