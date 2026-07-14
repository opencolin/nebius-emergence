"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Intake, { IntakePayload, cleanQuestion } from "@/components/intake";
import { saveCheck } from "@/lib/actions";

/* ------------------------------------------------------------------ types --- */
type AuditEvent = { seq: number; stage: string; actor: string; event: string; citation: string | null };
type Citation = { claim: string; source_ref: string };
type Classification = { code: string; confidence: number; gri_path: string[]; citations: Citation[] };
type DG = { regulated: boolean; un?: string | null; pi?: string | null; section?: string | null; marks: string[]; docs: string[]; reason?: string | null };
type Duty = { duty_pct: number; vat_pct: number; lane?: string | null };
type Screening = { hit: boolean; screened: boolean; matched_entity?: string | null; source?: string | null; programs: string[]; country?: string | null; error?: string | null; source_ref?: string | null };
type Verdict = { verdict: string; fired_rule?: string | null; citation?: string | null };
type Battery = { present: boolean; config?: string | null; chemistry?: string | null; wh_total?: number | null; cells?: number | null; soc_pct?: number | null };
type Profile = { description: string; battery: Battery; transport_mode: string; origin: string; destination: string; value_usd: number; consignee: string };
type ChainEntry = { seq: number; ts: string; event: AuditEvent; prev_hash: string; hash: string };
type Pkg = { profile?: Profile | null; needs_input?: { needs_input: boolean; question: string } | null; classification?: Classification | null; dg?: DG | null; duty?: Duty | null; screening?: Screening | null; verdict?: Verdict | null; audit_chain?: ChainEntry[] };
type VerifyResult = { valid: boolean; broken_at: number | null; entries: number; tampered_seq?: number | null; mode: "verify" | "tamper" };
type TelemModel = { model: string; role: string; calls: number; prompt_tokens: number; completion_tokens: number; cost_usd: number };
type Telem = { models: TelemModel[]; total: { calls: number; total_prompt_tokens: number; total_completion_tokens: number; total_cost_usd: number } };
type Corpus = Record<string, { source: string; text: string }>;
type SaveState = { status: "idle" | "saving" | "saved" | "error"; id?: number; error?: string };

// Same-origin by default: calls go to /api/* and Next rewrites them to the FastAPI
// backend (see next.config.ts). This lets a single origin (one ngrok tunnel) serve the
// whole demo. Override with NEXT_PUBLIC_API_BASE for a direct cross-origin backend.
const API = process.env.NEXT_PUBLIC_API_BASE ?? "/api";

// ngrok-free shows a browser-warning interstitial and will intercept client fetch()
// calls (returning HTML, not JSON) unless this header is present. Harmless off-ngrok.
const SKIP = { "ngrok-skip-browser-warning": "true" };

/* ------------------------------------------------------------- static maps --- */
const STAGE: Record<string, { label: string; color: string }> = {
  plan: { label: "PLAN", color: "var(--cyan)" },
  classify: { label: "CLASSIFY", color: "var(--violet)" },
  dangerous_goods: { label: "DG", color: "var(--warn)" },
  duty: { label: "DUTY", color: "var(--blue)" },
  screening: { label: "SCREEN", color: "#a65b86" },
  verify: { label: "VERIFY", color: "var(--ok)" },
  policy_gate: { label: "GATE", color: "var(--text)" },
};

function verdictMeta(v?: string | null) {
  switch (v) {
    case "APPROVE": return { label: "APPROVED", color: "var(--ok)" };
    case "BLOCK": return { label: "BLOCKED", color: "var(--danger)" };
    case "ESCALATE_TO_HUMAN": return { label: "ESCALATED", color: "var(--warn)" };
    default: return { label: "—", color: "var(--muted)" };
  }
}

const money = (n: number) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const num = (n: number) => n.toLocaleString("en-US");

/* ================================================================ component === */
export default function ClearPath() {
  const [corpus, setCorpus] = useState<Corpus>({});
  const [saveState, setSaveState] = useState<SaveState>({ status: "idle" });

  const [phase, setPhase] = useState<"idle" | "running" | "done" | "error">("idle");
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [telem, setTelem] = useState<Telem | null>(null);
  const [pkg, setPkg] = useState<Pkg | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [blockStop, setBlockStop] = useState(false);
  const [drawer, setDrawer] = useState<{ ref: string; source: string; text: string } | null>(null);
  const [verify, setVerify] = useState<VerifyResult | null>(null);

  const feedRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(`${API}/corpus`, { headers: SKIP }).then((r) => r.json()).then(setCorpus).catch(() => {});
  }, []);

  useEffect(() => {
    if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight;
  }, [events.length, pkg]);

  const verdict = pkg?.verdict?.verdict ?? null;
  const isBlock = verdict === "BLOCK";

  // map each audit event's seq -> its chain hash (for the per-line hash badges)
  const hashBySeq: Record<number, string> = {};
  (pkg?.audit_chain ?? []).forEach((c) => { hashBySeq[c.event.seq] = c.hash; });

  const runVerify = async (tamper: boolean) => {
    try {
      const r = await fetch(`${API}/${tamper ? "audit-tamper-demo" : "audit-verify"}`, { headers: SKIP });
      const d = await r.json();
      setVerify({ ...d, mode: tamper ? "tamper" : "verify" });
    } catch { /* ignore */ }
  };

  const run = useCallback(async (payload: IntakePayload) => {
    setPhase("running");
    setEvents([]);
    setTelem(null);
    setPkg(null);
    setErrorMsg("");
    setBlockStop(false);
    setVerify(null);
    setSaveState({ status: "idle" });
    try {
      const res = await fetch(`${API}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...SKIP },
        body: JSON.stringify(payload),
      });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      let sawError = false;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        // Split on a blank line, tolerating both LF-LF and CRLF-CRLF delimiters — some
        // proxies (Next rewrite + ngrok) rewrite SSE frame boundaries to \r\n\r\n.
        let m: RegExpMatchArray | null;
        while ((m = buf.match(/\r?\n\r?\n/))) {
          const frame = buf.slice(0, m.index);
          buf = buf.slice((m.index ?? 0) + m[0].length);
          const dataLine = frame.split(/\r?\n/).find((l) => l.startsWith("data:"));
          if (!dataLine) continue;
          const obj = JSON.parse(dataLine.slice(5).trim());
          switch (obj.type) {
            case "audit":
              setEvents((prev) => [...prev, obj.event as AuditEvent]);
              break;
            case "telemetry":
              setTelem({ models: obj.models, total: obj.total });
              break;
            case "package": {
              const p = obj.package as Pkg;
              setPkg(p);
              if (p?.verdict?.verdict === "BLOCK") {
                setBlockStop(true);
                setTimeout(() => setBlockStop(false), 950);
              }
              // Persist the completed check, scoped to the signed-in user (server action
              // verifies identity). We capture the result to offer "View in history";
              // a save failure is surfaced but never disrupts the run/verdict.
              if (p?.verdict?.verdict) {
                setSaveState({ status: "saving" });
                saveCheck(p)
                  .then((r) =>
                    setSaveState("id" in r ? { status: "saved", id: r.id } : { status: "error", error: r.error }),
                  )
                  .catch((e) => setSaveState({ status: "error", error: String(e) }));
              }
              break;
            }
            case "error":
              sawError = true;
              setErrorMsg(obj.message);
              setPhase("error");
              break;
            case "done":
            case "start":
              break;
          }
        }
      }
      if (!sawError) setPhase("done");
    } catch (e) {
      setErrorMsg(String(e));
      setPhase("error");
    }
  }, []);

  // Clear the result view for a fresh run. The intake stays mounted, so the user's
  // entered product (structured form / free text) is preserved for a quick re-run.
  const runAnother = useCallback(() => {
    setPhase("idle");
    setEvents([]);
    setTelem(null);
    setPkg(null);
    setErrorMsg("");
    setBlockStop(false);
    setVerify(null);
    setSaveState({ status: "idle" });
  }, []);

  const openCite = (key: string | null) => {
    if (!key) return;
    const entry = corpus[key];
    if (entry) setDrawer({ ref: key, source: entry.source, text: entry.text });
    else setDrawer({ ref: "policy citation", source: "Policy gate — fired-rule citation", text: key });
  };

  return (
    <div className="h-full flex flex-col text-[13px]">
      {/* ---------- three columns (page title lives in the app shell top bar) ---------- */}
      <main className="flex-1 flex min-h-0">
        {/* LEFT 25% — intake */}
        <section className="flex flex-col min-h-0 border-r" style={{ width: "25%", borderColor: "var(--line)" }}>
          <PanelHead label="SHIPMENT INTAKE" />
          <div className="p-4 flex-1 overflow-y-auto flex flex-col gap-4">
            <Intake
              onSubmit={run}
              running={phase === "running"}
              submitLabel="Run Compliance Check"
              needsInput={pkg?.needs_input?.question ?? null}
            />
            {phase !== "running" && pkg?.verdict?.verdict && (
              <ResultActions saveState={saveState} onRunAnother={runAnother} />
            )}
          </div>
        </section>

        {/* CENTER 45% — live audit feed */}
        <section className="flex flex-col min-h-0" style={{ width: "45%" }}>
          <PanelHead label="LIVE AUDIT FEED" right={
            <div className="flex items-center gap-2 text-[11px]">
              {pkg?.audit_chain && pkg.audit_chain.length > 0 && phase !== "running" && (
                <>
                  <button onClick={() => runVerify(false)} className="px-2 py-0.5 rounded" style={{ color: "var(--accent)", border: "1px solid var(--line-2)" }}>Verify chain</button>
                  <button onClick={() => runVerify(true)} className="px-2 py-0.5 rounded" style={{ color: "var(--warn)", border: "1px solid var(--line-2)" }}>Simulate tamper</button>
                  {verify && (
                    <span className="font-mono px-2 py-0.5 rounded" style={{ color: verify.valid ? "var(--accent)" : "var(--danger)", border: `1px solid ${verify.valid ? "var(--accent)" : "var(--danger)"}`, background: verify.valid ? "rgba(89, 128, 166,0.06)" : "rgba(255,77,77,0.08)" }}>
                      {verify.valid ? `✓ chain intact (${verify.entries} entries)` : `✗ tampered at #${verify.broken_at}`}
                    </span>
                  )}
                </>
              )}
              <span className="flex items-center gap-2 font-mono" style={{ color: phase === "running" ? "var(--accent)" : "var(--muted)" }}>
                <span className={`w-1.5 h-1.5 rounded-full ${phase === "running" ? "blink" : ""}`} style={{ background: phase === "running" ? "var(--accent)" : "var(--line-2)" }} />
                {phase === "running" ? "streaming" : phase === "done" ? "complete" : phase === "error" ? "error" : "idle"}
              </span>
            </div>
          } />
          <div
            className={`flex-1 min-h-0 m-3 rounded-lg flex flex-col ${blockStop ? "block-stop" : ""} ${phase === "running" ? "scanning" : ""}`}
            style={{ border: `1px solid ${isBlock ? "var(--danger)" : "var(--line-2)"}`, background: "var(--panel)", boxShadow: isBlock ? "0 0 24px rgba(255,77,77,0.25)" : "none" }}
          >
            {isBlock && pkg?.verdict && (
              <div className="banner-drop m-2 rounded-md px-3 py-2 flex items-start gap-3" style={{ background: "rgba(255,77,77,0.10)", border: "1px solid var(--danger)" }}>
                <span className="font-bold text-[11px] px-2 py-0.5 rounded shrink-0" style={{ background: "var(--danger)", color: "var(--on-accent)" }}>✕ {pkg.verdict.fired_rule}</span>
                <span className="text-[12px]" style={{ color: "var(--danger)" }}>{pkg.verdict.citation}</span>
              </div>
            )}
            <div ref={feedRef} className="flex-1 overflow-y-auto px-3 py-2 font-mono text-[12px] leading-[1.5]">
              {events.length === 0 && phase !== "running" && (
                <div className="h-full flex items-center justify-center text-center px-6" style={{ color: "var(--muted)" }}>
                  Run a compliance check to watch the verified reasoning stream in, step by step.
                </div>
              )}
              {events.map((e, i) => (
                <FeedLine key={i} e={e} corpus={corpus} onCite={openCite}
                  hash={hashBySeq[e.seq]}
                  tampered={verify?.mode === "tamper" && verify.broken_at != null && pkg?.audit_chain?.[verify.broken_at]?.event.seq === e.seq} />
              ))}
              {phase === "running" && (
                <div className="flex items-center gap-2 mt-1" style={{ color: "var(--muted)" }}>
                  <span className="blink">▌</span><span>awaiting next event…</span>
                </div>
              )}
              {phase === "error" && <div className="mt-2" style={{ color: "var(--danger)" }}>stream error: {errorMsg}</div>}
            </div>
          </div>
        </section>

        {/* RIGHT 30% — verdict + telemetry */}
        <section className="flex flex-col min-h-0 border-l overflow-y-auto" style={{ width: "30%", borderColor: "var(--line)" }}>
          <ProfileSummary pkg={pkg} />
          <VerdictCard pkg={pkg} phase={phase} onCite={openCite} />
          <TelemetryPanel telem={telem} />
        </section>
      </main>

      {/* ---------- citation drawer ---------- */}
      {drawer && (
        <>
          <div className="fixed inset-0 z-40" style={{ background: "rgba(0,0,0,0.5)" }} onClick={() => setDrawer(null)} />
          <aside className="fixed right-0 top-0 h-full z-50 flex flex-col banner-drop" style={{ width: 420, background: "var(--panel-2)", borderLeft: "1px solid var(--line-2)" }}>
            <div className="flex items-center justify-between px-4 h-12 border-b" style={{ borderColor: "var(--line)" }}>
              <span className="text-[11px] uppercase tracking-widest" style={{ color: "var(--accent)" }}>pinned source</span>
              <button onClick={() => setDrawer(null)} className="text-[18px] leading-none" style={{ color: "var(--muted)" }}>×</button>
            </div>
            <div className="p-4 overflow-y-auto">
              <div className="font-mono text-[11px] mb-1" style={{ color: "var(--accent)" }}>[{drawer.ref}]</div>
              <div className="text-[12px] mb-4" style={{ color: "var(--muted)" }}>{drawer.source}</div>
              <p className="text-[13px] leading-relaxed" style={{ color: "var(--text)" }}>{drawer.text}</p>
            </div>
          </aside>
        </>
      )}
    </div>
  );
}

/* ------------------------------------------------------------- subcomponents */
function PanelHead({ label, right }: { label: string; right?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between px-4 h-9 border-b shrink-0" style={{ borderColor: "var(--line)", background: "var(--bg-2)" }}>
      <span className="text-[11px] uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>{label}</span>
      {right}
    </div>
  );
}

function FeedLine({ e, corpus, onCite, hash, tampered }: { e: AuditEvent; corpus: Corpus; onCite: (k: string | null) => void; hash?: string; tampered?: boolean }) {
  const s = STAGE[e.stage] ?? { label: e.stage.toUpperCase(), color: "var(--muted)" };
  const isVerify = e.stage === "verify";
  const supported = isVerify ? e.event.startsWith("supported=True") : null;
  const isEngine = e.actor.startsWith("engine/");
  const citeKnown = e.citation ? !!corpus[e.citation] : false;
  return (
    <div className="line-in flex items-start gap-2 py-[3px]" style={tampered ? { background: "rgba(255,77,77,0.10)", borderRadius: 4 } : undefined}>
      <span className="shrink-0 text-[10px] font-semibold px-1.5 py-[1px] rounded" style={{ color: s.color, border: `1px solid ${s.color}`, opacity: 0.9 }}>{s.label}</span>
      <div className="min-w-0">
        <span style={{ color: isEngine ? "var(--blue)" : "var(--mono)" }} className="mr-2">{e.actor}</span>
        {isVerify && (
          <span className="mr-1 font-bold" style={{ color: supported ? "var(--accent)" : "var(--danger)" }}>{supported ? "✓" : "✗"}</span>
        )}
        <span style={{ color: "var(--text)" }}>{e.event}</span>
        {e.citation && (
          <button
            onClick={() => onCite(e.citation)}
            className="ml-2 align-baseline text-[10px] px-1.5 py-[1px] rounded"
            style={{ color: citeKnown ? "var(--accent)" : "var(--muted)", border: `1px solid ${citeKnown ? "var(--accent)" : "var(--line-2)"}`, background: "rgba(89, 128, 166,0.04)" }}
            title="view source"
          >
            🔗 {citeKnown ? e.citation : "citation"}
          </button>
        )}
        {hash && (
          <span className="ml-2 align-baseline text-[10px] px-1.5 py-[1px] rounded font-mono" title={`sha256: ${hash}${tampered ? "  — recomputed hash no longer matches (tampered)" : ""}`}
            style={{ color: tampered ? "var(--danger)" : "var(--muted)", border: `1px solid ${tampered ? "var(--danger)" : "var(--line-2)"}` }}>
            ⛓ {hash.slice(0, 8)}
          </span>
        )}
      </div>
    </div>
  );
}

/* Compact read-only summary of the profile the pipeline actually ran on — most
   useful for free-text runs, where it confirms what the planner parsed. */
function ProfileSummary({ pkg }: { pkg: Pkg | null }) {
  const p = pkg?.profile;
  if (!p) return null;
  return (
    <div className="p-3 border-b" style={{ borderColor: "var(--line)" }}>
      <PanelHeadInline label="PRODUCT" />
      <div className="rounded-lg p-3 mt-2" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
        <div className="font-medium mb-2" style={{ color: "var(--text)" }}>{p.description}</div>
        <Row k="Route" v={`${p.origin} → ${p.destination} · ${p.transport_mode}`} />
        <Row k="Consignee" v={p.consignee} />
        <Row k="Value" v={money(p.value_usd)} />
        {p.battery?.present && (
          <Row k="Battery" v={`${p.battery.chemistry ?? "?"} · ${p.battery.config ?? "?"} · ${p.battery.wh_total ?? "?"} Wh · SOC ${p.battery.soc_pct ?? "?"}%`} />
        )}
      </div>
    </div>
  );
}

/* Post-run actions: save status + "View in history" / "Run another". */
function ResultActions({ saveState, onRunAnother }: { saveState: SaveState; onRunAnother: () => void }) {
  return (
    <div className="rounded-lg p-3 flex flex-col gap-2.5" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
      <div className="text-[11px] font-mono">
        {saveState.status === "saving" && <span className="blink" style={{ color: "var(--muted)" }}>saving to your history…</span>}
        {saveState.status === "saved" && <span style={{ color: "var(--accent)" }}>✓ Saved to your history</span>}
        {saveState.status === "error" && <span style={{ color: "var(--warn)" }}>⚠ Not saved: {saveState.error}</span>}
        {saveState.status === "idle" && <span style={{ color: "var(--muted)" }}>run complete</span>}
      </div>
      <div className="flex items-center gap-2">
        {saveState.status === "saved" && saveState.id != null && (
          <Link href={`/app/history/${saveState.id}`} className="flex-1 text-center text-[12px] font-semibold py-2 rounded-md" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>
            View in history
          </Link>
        )}
        <button onClick={onRunAnother} className="flex-1 text-[12px] font-semibold py-2 rounded-md" style={{ color: "var(--text)", border: "1px solid var(--line-2)" }}>
          Run another
        </button>
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3 py-[3px] text-[12px] border-b last:border-b-0" style={{ borderColor: "var(--line)" }}>
      <span style={{ color: "var(--muted)" }}>{k}</span>
      <span className="text-right font-mono" style={{ color: "var(--text)" }}>{v}</span>
    </div>
  );
}

function VerdictCard({ pkg, phase, onCite }: { pkg: Pkg | null; phase: string; onCite: (k: string | null) => void }) {
  const v = pkg?.verdict?.verdict ?? null;
  const meta = verdictMeta(v);
  const c = pkg?.classification;
  const dg = pkg?.dg;
  const duty = pkg?.duty;
  const scr = pkg?.screening;
  const prof = pkg?.profile;

  let dutyRows: { k: string; v: string; hint?: string }[] = [];
  if (duty && prof) {
    const val = prof.value_usd;
    const dutyAmt = (val * duty.duty_pct) / 100;
    const vatBase = val + dutyAmt;
    const vatAmt = (vatBase * duty.vat_pct) / 100;
    dutyRows = [
      { k: "Customs value", v: money(val) },
      { k: `Duty @ ${duty.duty_pct}%`, v: money(dutyAmt), hint: `${money(val)} × ${duty.duty_pct}%` },
      { k: `VAT @ ${duty.vat_pct}%`, v: money(vatAmt), hint: `(${money(val)} + ${money(dutyAmt)}) × ${duty.vat_pct}%` },
      { k: "Landed total", v: money(val + dutyAmt + vatAmt) },
    ];
  }

  return (
    <div className="p-3 border-b" style={{ borderColor: "var(--line)" }}>
      <PanelHeadInline label="VERDICT" />
      <div className="rounded-lg mt-2 mb-3 px-4 py-4 flex items-center justify-between"
        style={{ background: v ? `color-mix(in srgb, ${meta.color} 12%, transparent)` : "var(--panel-2)", border: `1px solid ${v ? meta.color : "var(--line-2)"}` }}>
        <span className="text-2xl font-bold tracking-wide" style={{ color: meta.color }}>{v ? meta.label : phase === "running" ? "…" : "—"}</span>
        {pkg?.verdict?.fired_rule && (
          <span className="text-[11px] font-mono px-2 py-1 rounded" style={{ color: meta.color, border: `1px solid ${meta.color}` }}>{pkg.verdict.fired_rule}</span>
        )}
      </div>

      {!pkg && phase === "running" && <div className="text-[12px]" style={{ color: "var(--muted)" }}>awaiting verdict…</div>}

      {c && (
        <Block title="Classification">
          <div className="flex items-center gap-2">
            <span className="font-mono px-2 py-0.5 rounded" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)", color: "var(--violet)" }}>HTS {c.code}</span>
            <span className="text-[12px]" style={{ color: "var(--muted)" }}>confidence {(c.confidence * 100).toFixed(0)}%</span>
          </div>
        </Block>
      )}

      {dg && (
        <Block title="Dangerous Goods">
          {dg.regulated ? (
            <div className="grid grid-cols-2 gap-y-1 text-[12px]">
              <Kv k="UN" v={dg.un ?? "—"} />
              <Kv k="Packing" v={dg.pi ?? "—"} />
              <Kv k="Section" v={dg.section ?? "—"} />
              <Kv k="Regulated" v="yes" color="var(--warn)" />
              {dg.marks?.length > 0 && <div className="col-span-2 mt-1"><span style={{ color: "var(--muted)" }}>Marks: </span><span className="font-mono" style={{ color: "var(--text)" }}>{dg.marks.join(", ")}</span></div>}
            </div>
          ) : (
            <div className="text-[12px]" style={{ color: "var(--accent)" }}>not regulated</div>
          )}
        </Block>
      )}

      {dutyRows.length > 0 && (
        <Block title="Duty & VAT">
          <div className="font-mono text-[12px]">
            {dutyRows.map((r, i) => (
              <div key={i} className={`flex items-baseline justify-between py-[2px] ${i === dutyRows.length - 1 ? "mt-1 pt-1 border-t" : ""}`} style={{ borderColor: "var(--line)" }}>
                <span style={{ color: "var(--muted)" }}>{r.k}</span>
                <div className="text-right">
                  <div style={{ color: i === dutyRows.length - 1 ? "var(--text)" : "var(--mono)" }}>{r.v}</div>
                  {r.hint && <div className="text-[10px]" style={{ color: "var(--line-2)" }}>{r.hint}</div>}
                </div>
              </div>
            ))}
            {duty?.lane && <div className="text-[10px] mt-1" style={{ color: "var(--muted)" }}>lane: {duty.lane}</div>}
          </div>
        </Block>
      )}

      {scr && (
        <Block title="Restricted-Party Screening">
          {scr.hit ? (
            <div className="rounded-md px-2 py-2" style={{ background: "rgba(255,182,77,0.08)", border: "1px solid var(--warn)" }}>
              <div className="font-semibold" style={{ color: "var(--warn)" }}>⚠ MATCH — {scr.matched_entity}</div>
              <div className="text-[12px] mt-1" style={{ color: "var(--text)" }}>{scr.source}</div>
              <div className="text-[12px]" style={{ color: "var(--muted)" }}>
                {scr.programs?.length ? `programs: ${scr.programs.join(", ")}` : ""}{scr.country ? ` · country: ${scr.country}` : ""}
              </div>
              <button onClick={() => onCite(scr.source_ref ?? "TRADE_GOV_CSL")} className="mt-2 text-[10px] px-1.5 py-[1px] rounded" style={{ color: "var(--warn)", border: "1px solid var(--warn)" }}>🔗 live CSL source</button>
            </div>
          ) : scr.screened === false ? (
            <div className="text-[12px]" style={{ color: "var(--warn)" }}>screening incomplete — {scr.error} (escalated; uncertainty never approves)</div>
          ) : (
            <div className="text-[12px]" style={{ color: "var(--accent)" }}>✓ no match — cleared against live trade.gov CSL</div>
          )}
        </Block>
      )}

      {dg?.docs && dg.docs.length > 0 && (
        <Block title="Document Checklist">
          {dg.docs.map((d, i) => (
            <div key={i} className="flex items-center gap-2 text-[12px] py-[2px]">
              <span style={{ color: "var(--accent)" }}>☑</span><span style={{ color: "var(--text)" }}>{d}</span>
            </div>
          ))}
        </Block>
      )}

      {pkg?.needs_input && (
        <div className="rounded-md px-3 py-2 mt-2" style={{ background: "rgba(255,182,77,0.08)", border: "1px solid var(--warn)" }}>
          <div className="font-semibold" style={{ color: "var(--warn)" }}>A few more details needed</div>
          <div className="text-[12px]" style={{ color: "var(--text)" }}>{cleanQuestion(pkg.needs_input.question)}</div>
          <div className="text-[11px] mt-1" style={{ color: "var(--muted)" }}>Add them in the intake on the left, or switch to the structured form.</div>
        </div>
      )}
    </div>
  );
}

function PanelHeadInline({ label }: { label: string }) {
  return <span className="text-[11px] uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>{label}</span>;
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-3">
      <div className="text-[10px] uppercase tracking-widest mb-1.5" style={{ color: "var(--muted)" }}>{title}</div>
      {children}
    </div>
  );
}

function Kv({ k, v, color }: { k: string; v: string; color?: string }) {
  return (
    <div>
      <span style={{ color: "var(--muted)" }}>{k}: </span>
      <span className="font-mono" style={{ color: color ?? "var(--text)" }}>{v}</span>
    </div>
  );
}

function TelemetryPanel({ telem }: { telem: Telem | null }) {
  const total = telem?.total.total_cost_usd ?? 0;
  return (
    <div className="p-3">
      <PanelHeadInline label="TELEMETRY" />
      <div className="mt-2 rounded-lg overflow-hidden" style={{ border: "1px solid var(--line-2)" }}>
        <div className="grid grid-cols-[1fr_auto_auto] gap-x-3 px-3 py-1.5 text-[10px] uppercase tracking-wider" style={{ background: "var(--bg-2)", color: "var(--muted)" }}>
          <span>model</span><span className="text-right">calls</span><span className="text-right">tokens</span>
        </div>
        {(telem?.models ?? []).map((m) => (
          <div key={m.model} className="grid grid-cols-[1fr_auto_auto] gap-x-3 px-3 py-1.5 items-center" style={{ borderTop: "1px solid var(--line)" }}>
            <div className="min-w-0">
              <div className="font-mono text-[11px] truncate" style={{ color: "var(--text)" }}>{m.model}</div>
              <div className="text-[10px]" style={{ color: "var(--muted)" }}>{m.role} · {money(m.cost_usd)}</div>
            </div>
            <span className="text-right font-mono text-[12px]" style={{ color: "var(--mono)" }}>{m.calls}</span>
            <span className="text-right font-mono text-[12px]" style={{ color: "var(--mono)" }}>{num(m.prompt_tokens + m.completion_tokens)}</span>
          </div>
        ))}
        {(!telem || telem.models.length === 0) && (
          <div className="px-3 py-3 text-[12px]" style={{ color: "var(--muted)" }}>no model calls yet</div>
        )}
      </div>

      <div className="mt-3 rounded-lg px-3 py-3 flex items-center justify-between" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
        <div>
          <div className="text-[10px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>run cost</div>
          <div className="text-[10px]" style={{ color: "var(--muted)" }}>typical broker consult: $50–150</div>
        </div>
        <span key={total} className="count-pop font-mono text-xl font-bold" style={{ color: "var(--accent)" }}>
          ${total.toFixed(4)}
        </span>
      </div>
    </div>
  );
}
