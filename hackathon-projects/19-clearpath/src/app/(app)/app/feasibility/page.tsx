"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Intake, { IntakePayload } from "@/components/intake";

/* ------------------------------------------------------------------ types --- */
type Status = "SHIP" | "CONDITIONAL" | "CLOSED";
type Cell = {
  carrier: string; carrier_label: string; country: string; country_label: string; flag: string;
  un: string | null; status: Status; conditions: string[]; reason: string | null; service: string | null;
};
type Matrix = {
  un: string | null; cells: Cell[];
  summary: { ship: number; conditional: number; closed: number }; cheapest_open: Cell | null;
};
type Battery = { present: boolean; config?: string | null; chemistry?: string | null; wh_total?: number | null; cells?: number | null; soc_pct?: number | null };
type Profile = { description: string; battery: Battery; transport_mode: string; origin: string; destination: string; value_usd: number; consignee: string };
type TelemModel = { model: string; role: string; calls: number; prompt_tokens: number; completion_tokens: number; cost_usd: number };
type Telem = { models: TelemModel[]; total: { calls: number; total_cost_usd: number } };

const API = process.env.NEXT_PUBLIC_API_BASE ?? "/api";
const SKIP = { "ngrok-skip-browser-warning": "true" };

const STATUS_CLASS: Record<Status, string> = { SHIP: "mcell-ship", CONDITIONAL: "mcell-cond", CLOSED: "mcell-closed" };
const STATUS_TEXT: Record<Status, string> = { SHIP: "SHIP", CONDITIONAL: "COND", CLOSED: "CLOSED" };
const PI: Record<string, string> = { UN3481: "PI967", UN3480: "PI965" };

const money = (n: number) => `$${n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function oneLiner(c: Cell): string {
  if (c.status === "CLOSED") return c.reason ?? "Not accepted";
  if (c.status === "CONDITIONAL") return c.conditions.join(" · ");
  return c.service ?? "Accepted as-is";
}

/* ================================================================ component === */
export default function FeasibilityPage() {
  const [phase, setPhase] = useState<"idle" | "running" | "done" | "error">("idle");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [matrix, setMatrix] = useState<Matrix | null>(null);
  const [telem, setTelem] = useState<Telem | null>(null);
  const [soc, setSoc] = useState(30);
  const [revealed, setRevealed] = useState(0);
  const [cascadeKey, setCascadeKey] = useState(0);
  const [selectedCell, setSelectedCell] = useState<Cell | null>(null);
  const [hover, setHover] = useState<{ c: Cell; x: number; y: number } | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const socTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const whatifSeq = useRef(0);

  // cascade: reveal cells one-by-one on each fresh solve (NOT on what-if updates)
  useEffect(() => {
    if (!cascadeKey || !matrix) return;
    const total = matrix.cells.length;
    // Intentional reset before the reveal cascade; deferring it would flash the
    // previous solve's cells for a frame.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRevealed(0);
    let n = 0;
    const iv = setInterval(() => {
      n += 1;
      setRevealed(n);
      if (n >= total) clearInterval(iv);
    }, 50);
    return () => clearInterval(iv);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cascadeKey]);

  const solve = useCallback(async (payload: IntakePayload) => {
    setPhase("running");
    setMatrix(null);
    setSelectedCell(null);
    setErrorMsg("");
    try {
      const res = await fetch(`${API}/feasibility`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...SKIP },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.needs_input) {
        setErrorMsg(data.needs_input.question);
        setPhase("error");
        return;
      }
      setProfile(data.profile);
      setSoc(Math.round(data.profile?.battery?.soc_pct ?? 30));
      setTelem(data.telemetry ?? null);
      setMatrix(data.matrix);
      setCascadeKey((k) => k + 1);
      setPhase("done");
    } catch (e) {
      setErrorMsg(String(e));
      setPhase("error");
    }
  }, []);

  const doWhatif = useCallback(async (v: number) => {
    if (!profile) return;
    const seq = ++whatifSeq.current;
    try {
      const res = await fetch(`${API}/feasibility/whatif`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...SKIP },
        body: JSON.stringify({ profile, soc_pct: v }),
      });
      const data = await res.json();
      if (seq !== whatifSeq.current) return; // ignore stale
      setMatrix(data.matrix); // re-color only; revealed stays full (no cascade)
    } catch { /* engine-only; ignore transient */ }
  }, [profile]);

  const onSoc = (v: number) => {
    setSoc(v);
    if (socTimer.current) clearTimeout(socTimer.current);
    socTimer.current = setTimeout(() => doWhatif(v), 150);
  };

  // derive carriers (rows) + countries (cols) + index map from the cells
  const cells = matrix?.cells ?? [];
  const carriers: { key: string; label: string }[] = [];
  const countries: { key: string; label: string; flag: string }[] = [];
  const seenC = new Set<string>();
  const seenK = new Set<string>();
  const cellAt = new Map<string, Cell>();
  const idxAt = new Map<string, number>();
  cells.forEach((c, i) => {
    if (!seenC.has(c.carrier)) { seenC.add(c.carrier); carriers.push({ key: c.carrier, label: c.carrier_label }); }
    if (!seenK.has(c.country)) { seenK.add(c.country); countries.push({ key: c.country, label: c.country_label, flag: c.flag }); }
    cellAt.set(`${c.carrier}|${c.country}`, c);
    idxAt.set(`${c.carrier}|${c.country}`, i);
  });

  const s = matrix?.summary;
  const co = matrix?.cheapest_open;

  return (
    <div className="h-full flex flex-col">
      {/* page title lives in the app shell top bar */}
      <div className="flex-1 min-h-0 flex text-[13px]">
      {/* ---------------- LEFT: intake / controls ---------------- */}
      <section className="flex flex-col min-h-0 border-r overflow-y-auto" style={{ width: 320, borderColor: "var(--line)" }}>
        <div className="flex items-center h-9 px-4 border-b shrink-0" style={{ borderColor: "var(--line)", background: "var(--bg-2)" }}>
          <span className="text-[11px] uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>Shipment</span>
        </div>
        <div className="p-4 flex flex-col gap-4">
          {!matrix ? (
            <>
              <Intake onSubmit={solve} running={phase === "running"} submitLabel="Solve Feasibility" />
              {phase === "error" && <div className="text-[12px]" style={{ color: "var(--warn)" }}>{errorMsg}</div>}
            </>
          ) : (
            <>
              {/* product card */}
              <div className="rounded-lg p-3" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>product</span>
                  <button onClick={() => { setPhase("idle"); setMatrix(null); }} className="text-[11px] px-2 py-0.5 rounded" style={{ color: "var(--accent)", border: "1px solid var(--line-2)" }}>+ New</button>
                </div>
                <div className="font-medium mb-1" style={{ color: "var(--text)" }}>{profile?.description}</div>
                <div className="text-[12px] font-mono" style={{ color: "var(--muted)" }}>
                  {profile?.origin} → {profile?.destination} · {profile?.transport_mode}<br />
                  {profile?.battery?.chemistry} · {profile?.battery?.config}<br />
                  <span style={{ color: "var(--violet)" }}>{matrix?.un} / {matrix?.un ? PI[matrix.un] : ""}</span>
                </div>
              </div>

              {/* SOC slider */}
              <div className="rounded-lg p-3" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[11px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>state of charge</span>
                  <span className="font-mono font-bold text-[15px]" style={{ color: soc > 30 ? "var(--danger)" : "var(--accent)" }}>{soc}%</span>
                </div>
                <input type="range" min={0} max={100} value={soc} onChange={(e) => onSoc(Number(e.target.value))}
                  className="w-full" style={{ accentColor: soc > 30 ? "var(--danger)" : "var(--accent)" }} />
                <div className="flex justify-between text-[10px] mt-1" style={{ color: "var(--muted)" }}>
                  <span>0%</span>
                  <span style={{ color: "var(--warn)" }}>▲ 30% PI965 limit</span>
                  <span>100%</span>
                </div>
                <div className="text-[10px] mt-1" style={{ color: "var(--muted)" }}>
                  {matrix?.un === "UN3480" ? "Above 30% closes air lanes for standalone cells." : "SOC limit applies to standalone cells (UN3480)."}
                </div>
              </div>

              {/* telemetry mini */}
              {telem && telem.models.length > 0 && (
                <div className="rounded-lg p-3" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
                  <div className="text-[11px] uppercase tracking-widest mb-2" style={{ color: "var(--muted)" }}>telemetry (planner)</div>
                  {telem.models.map((m) => (
                    <div key={m.model} className="flex justify-between text-[11px] font-mono py-0.5">
                      <span className="truncate mr-2" style={{ color: "var(--text)" }}>{m.model}</span>
                      <span style={{ color: "var(--muted)" }}>{m.calls}c · {m.prompt_tokens + m.completion_tokens}t</span>
                    </div>
                  ))}
                  <div className="flex justify-between mt-1 pt-1 border-t text-[11px]" style={{ borderColor: "var(--line)" }}>
                    <span style={{ color: "var(--muted)" }}>run cost</span>
                    <span className="font-mono font-bold" style={{ color: "var(--accent)" }}>{money(telem.total.total_cost_usd)}</span>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </section>

      {/* ---------------- MAIN: matrix ---------------- */}
      <section className="flex-1 flex flex-col min-h-0">
        <div className="flex items-center justify-between h-9 px-4 border-b shrink-0" style={{ borderColor: "var(--line)", background: "var(--bg-2)" }}>
          <span className="text-[11px] uppercase tracking-[0.2em]" style={{ color: "var(--muted)" }}>Feasibility Matrix</span>
          {matrix?.un && <span className="text-[11px] font-mono px-2 py-0.5 rounded" style={{ color: "var(--violet)", border: "1px solid var(--line-2)" }}>{matrix.un} · {PI[matrix.un] ?? ""}</span>}
        </div>

        {/* summary strip */}
        {s && (
          <div className="flex items-center gap-4 px-4 py-2 border-b text-[12px] shrink-0" style={{ borderColor: "var(--line)" }}>
            <span><b style={{ color: "var(--accent)" }}>{s.ship}</b> <span style={{ color: "var(--muted)" }}>open</span></span>
            <span><b style={{ color: "var(--warn)" }}>{s.conditional}</b> <span style={{ color: "var(--muted)" }}>conditional</span></span>
            <span><b style={{ color: "var(--danger)" }}>{s.closed}</b> <span style={{ color: "var(--muted)" }}>closed</span></span>
            <span className="ml-auto" style={{ color: "var(--muted)" }}>
              cheapest open lane: <b style={{ color: co ? "var(--accent)" : "var(--muted)" }}>{co ? `${co.carrier_label} · ${co.country_label}` : "none"}</b>
            </span>
          </div>
        )}

        {/* grid */}
        <div className="flex-1 overflow-auto p-5">
          {!matrix && phase !== "running" && (
            <div className="h-full flex items-center justify-center text-center" style={{ color: "var(--muted)" }}>
              Load a product and solve to map every carrier × destination lane.
            </div>
          )}
          {phase === "running" && !matrix && (
            <div className="h-full flex items-center justify-center" style={{ color: "var(--muted)" }}>
              <span className="blink">running planner…</span>
            </div>
          )}
          {matrix && (
            <div className="inline-grid gap-2" style={{ gridTemplateColumns: `150px repeat(${countries.length}, minmax(96px, 1fr))` }}>
              {/* header row */}
              <div />
              {countries.map((c) => (
                <div key={c.key} className="text-center pb-1">
                  <div className="text-[18px] leading-none">{c.flag}</div>
                  <div className="text-[11px] font-mono mt-0.5" style={{ color: "var(--muted)" }}>{c.key}</div>
                </div>
              ))}
              {/* rows */}
              {carriers.map((cr) => (
                <ContentsRow key={cr.key}>
                  <div className="flex items-center text-[12px] font-medium pr-2" style={{ color: "var(--text)" }}>{cr.label}</div>
                  {countries.map((ct) => {
                    const key = `${cr.key}|${ct.key}`;
                    const cell = cellAt.get(key)!;
                    const i = idxAt.get(key)!;
                    const shown = i < revealed;
                    const cls = shown ? `${STATUS_CLASS[cell.status]} mcell-pop mcell-live` : "mcell-pending";
                    return (
                      <div key={key}
                        className={`mcell ${cls} h-12 flex items-center justify-center text-[11px] font-semibold tracking-wide select-none`}
                        onMouseEnter={(e) => shown && setHover({ c: cell, x: e.clientX, y: e.clientY })}
                        onMouseMove={(e) => shown && setHover({ c: cell, x: e.clientX, y: e.clientY })}
                        onMouseLeave={() => setHover(null)}
                        onClick={() => shown && (setSelectedCell(cell), setHover(null))}>
                        {shown ? STATUS_TEXT[cell.status] : "···"}
                      </div>
                    );
                  })}
                </ContentsRow>
              ))}
            </div>
          )}
        </div>
      </section>
      </div>

      {/* ---------------- hover tooltip ---------------- */}
      {hover && (
        <div className="fixed z-50 pointer-events-none rounded-md px-3 py-2 max-w-xs"
          style={{ left: Math.min(hover.x + 14, (typeof window !== "undefined" ? window.innerWidth : 1200) - 280), top: hover.y + 14, background: "var(--panel-2)", border: "1px solid var(--line-2)", boxShadow: "0 6px 20px rgba(0,0,0,0.5)" }}>
          <div className="text-[11px] font-mono mb-0.5" style={{ color: "var(--muted)" }}>
            {hover.c.carrier_label} → {hover.c.flag} {hover.c.country_label}
          </div>
          <div className="text-[12px]" style={{ color: hover.c.status === "SHIP" ? "var(--accent)" : hover.c.status === "CONDITIONAL" ? "var(--warn)" : "var(--danger)" }}>
            {hover.c.status}
          </div>
          <div className="text-[12px] mt-0.5" style={{ color: "var(--text)" }}>{oneLiner(hover.c)}</div>
        </div>
      )}

      {/* ---------------- cell drawer ---------------- */}
      {selectedCell && (
        <>
          <div className="fixed inset-0 z-40" style={{ background: "rgba(0,0,0,0.5)" }} onClick={() => setSelectedCell(null)} />
          <aside className="fixed right-0 top-0 h-full z-50 flex flex-col banner-drop" style={{ width: 380, background: "var(--panel-2)", borderLeft: "1px solid var(--line-2)" }}>
            <div className="flex items-center justify-between px-4 h-12 border-b" style={{ borderColor: "var(--line)" }}>
              <span className="text-[11px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>lane detail</span>
              <button onClick={() => setSelectedCell(null)} className="text-[18px] leading-none" style={{ color: "var(--muted)" }}>×</button>
            </div>
            <div className="p-4 overflow-y-auto">
              <div className="text-[15px] font-medium mb-1" style={{ color: "var(--text)" }}>
                {selectedCell.carrier_label} <span style={{ color: "var(--muted)" }}>→</span> {selectedCell.flag} {selectedCell.country_label}
              </div>
              <div className="inline-block text-[12px] font-bold px-2 py-0.5 rounded mb-3"
                style={{
                  color: selectedCell.status === "SHIP" ? "var(--accent)" : selectedCell.status === "CONDITIONAL" ? "var(--warn)" : "var(--danger)",
                  border: `1px solid ${selectedCell.status === "SHIP" ? "var(--accent)" : selectedCell.status === "CONDITIONAL" ? "var(--warn)" : "var(--danger)"}`,
                }}>
                {selectedCell.status}
              </div>

              <Kv k="UN / PI" v={`${selectedCell.un ?? "—"} / ${selectedCell.un ? PI[selectedCell.un] ?? "—" : "—"}`} />
              {selectedCell.service && <Kv k="Service" v={selectedCell.service} />}

              {selectedCell.status === "CONDITIONAL" && selectedCell.conditions.length > 0 && (
                <div className="mt-3">
                  <div className="text-[10px] uppercase tracking-widest mb-2" style={{ color: "var(--muted)" }}>unlock conditions</div>
                  {selectedCell.conditions.map((c, i) => (
                    <div key={i} className="flex items-center gap-2 text-[12px] py-1">
                      <span style={{ color: "var(--warn)" }}>☐</span><span style={{ color: "var(--text)" }}>{c}</span>
                    </div>
                  ))}
                </div>
              )}
              {selectedCell.status === "CLOSED" && (
                <div className="mt-3 rounded-md px-3 py-2" style={{ background: "rgba(255,77,77,0.08)", border: "1px solid var(--danger)" }}>
                  <div className="text-[10px] uppercase tracking-widest mb-1" style={{ color: "var(--danger)" }}>closed</div>
                  <div className="text-[12px]" style={{ color: "var(--danger)" }}>{selectedCell.reason}</div>
                </div>
              )}
              {selectedCell.status === "SHIP" && (
                <div className="mt-3 text-[12px]" style={{ color: "var(--accent)" }}>✓ Accepted as-is — no special conditions.</div>
              )}
            </div>
          </aside>
        </>
      )}
    </div>
  );
}

/* React fragment that still participates in the parent grid (so row cells align) */
function ContentsRow({ children }: { children: React.ReactNode }) {
  return <div className="contents">{children}</div>;
}

function Kv({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3 py-1.5 text-[12px] border-b" style={{ borderColor: "var(--line)" }}>
      <span style={{ color: "var(--muted)" }}>{k}</span>
      <span className="text-right font-mono" style={{ color: "var(--text)" }}>{v}</span>
    </div>
  );
}
