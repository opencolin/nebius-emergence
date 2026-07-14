"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { getSettingsAction, saveProduct, deleteProduct } from "@/lib/settings-actions";
import type { SavedProduct } from "@/lib/user-settings";

/* ------------------------------------------------------------------ *
 * ClearPath shipment intake — three production-grade ways to describe
 * YOUR product, then hand a payload to the run pipeline:
 *   1. Structured  → builds a ProductProfile directly (no LLM, instant)
 *   2. Free text   → runs the planner (asks for missing fields, gracefully)
 *   3. Upload MSDS → extracts battery specs from a PDF, pre-fills the form
 * The verdict pipeline / engines / gate / saving are unchanged; this file
 * only owns the INPUT experience.
 * ------------------------------------------------------------------ */

export type IntakePayload = { id?: string; text?: string; profile?: Record<string, unknown> };

type Mode = "structured" | "free" | "msds";

type MsdsExtract = { chemistry: string | null; wh: number | null; cells: number | null; config: string | null; un38_3: boolean | null };
type MsdsState = { status: "idle" | "loading" | "done" | "error"; data?: MsdsExtract; error?: string };

type Form = {
  name: string;
  description: string;
  chemistry: string; // li-ion | li-metal | none
  config: string;
  whPerCell: number;
  cells: number;
  soc: number;
  mode: string;
  origin: string;
  dest: string;
  value: number;
  consignee: string;
};

const API = process.env.NEXT_PUBLIC_API_BASE ?? "/api";
const SKIP = { "ngrok-skip-browser-warning": "true" };

const DEFAULT_FORM: Form = {
  name: "",
  description: "",
  chemistry: "li-ion",
  config: "installed_in_equipment",
  whPerCell: 5,
  cells: 1,
  soc: 30,
  mode: "air",
  origin: "HK",
  dest: "DE",
  value: 100,
  consignee: "",
};

const CONFIGS = [
  ["installed_in_equipment", "installed in equipment"],
  ["standalone_cells", "standalone cells"],
  ["packed_with_equipment", "packed with equipment"],
];
const CHEMS = [
  ["li-ion", "lithium-ion"],
  ["li-metal", "lithium-metal"],
  ["none", "no battery"],
];
const MODES = [
  ["air", "Air"],
  ["road", "Road"],
  ["sea", "Sea"],
  ["postal", "Postal"],
];

type Country = { value: string; label: string; flag: string };
// Scoped to the lanes the pipeline actually knows: duty is computed for CN/HK → DE,
// destinations mirror the country policy table. Offering unknown countries would
// silently produce an "unsupported lane" — so we keep the picker honest.
const ORIGINS: Country[] = [
  { value: "CN", label: "China", flag: "🇨🇳" },
  { value: "HK", label: "Hong Kong SAR", flag: "🇭🇰" },
];
const DESTINATIONS: Country[] = [
  { value: "DE", label: "Germany", flag: "🇩🇪" },
  { value: "FR", label: "France", flag: "🇫🇷" },
  { value: "GB", label: "United Kingdom", flag: "🇬🇧" },
  { value: "US", label: "United States", flag: "🇺🇸" },
  { value: "JP", label: "Japan", flag: "🇯🇵" },
  { value: "AE", label: "United Arab Emirates", flag: "🇦🇪" },
];

/** Reconstruct the editable Form from a stored ProductProfile (best-effort, for reuse). */
function profileToForm(profile: Record<string, unknown>): Form {
  const bat = (profile.battery ?? {}) as Record<string, unknown>;
  const present = bat.present !== false;
  const cells = typeof bat.cells === "number" && bat.cells > 0 ? bat.cells : 1;
  const whTotalV = typeof bat.wh_total === "number" ? bat.wh_total : 0;
  const full = String(profile.description ?? "");
  const sep = full.indexOf(" — ");
  return {
    name: sep >= 0 ? full.slice(0, sep) : full,
    description: sep >= 0 ? full.slice(sep + 3) : "",
    chemistry: present ? (typeof bat.chemistry === "string" ? bat.chemistry : "li-ion") : "none",
    config: typeof bat.config === "string" ? bat.config : "installed_in_equipment",
    whPerCell: present ? Math.round((whTotalV / cells) * 1000) / 1000 : 5,
    cells,
    soc: typeof bat.soc_pct === "number" ? bat.soc_pct : 30,
    mode: typeof profile.transport_mode === "string" ? profile.transport_mode : "air",
    origin: typeof profile.origin === "string" ? profile.origin : "HK",
    dest: typeof profile.destination === "string" ? profile.destination : "DE",
    value: typeof profile.value_usd === "number" ? profile.value_usd : 100,
    consignee: typeof profile.consignee === "string" ? profile.consignee : "",
  };
}

/** Total watt-hours from per-cell × cells, rounded to milli-Wh. */
const whTotal = (f: Form) => Math.round((f.whPerCell || 0) * (f.cells || 0) * 1000) / 1000;

function buildProfile(f: Form): Record<string, unknown> {
  const present = f.chemistry !== "none";
  const name = f.name.trim() || "Untitled shipment";
  const desc = f.description.trim();
  return {
    description: desc ? `${name} — ${desc}` : name,
    battery: present
      ? { present: true, config: f.config, chemistry: f.chemistry, wh_total: whTotal(f), cells: f.cells, soc_pct: f.soc }
      : { present: false, config: null, chemistry: null, wh_total: null, cells: null, soc_pct: null },
    transport_mode: f.mode,
    origin: f.origin,
    destination: f.dest,
    value_usd: f.value,
    consignee: f.consignee.trim(),
  };
}

/** Strip the planner's raw "(parser detail: …)" tail so users see a clean ask. */
export function cleanQuestion(q?: string | null): string {
  if (!q) return "";
  return q.replace(/\s*\(parser detail:[\s\S]*\)\s*$/i, "").trim();
}

export default function Intake({
  onSubmit,
  running,
  submitLabel,
  needsInput,
}: {
  onSubmit: (p: IntakePayload) => void;
  running: boolean;
  submitLabel: string;
  needsInput?: string | null;
}) {
  const [mode, setMode] = useState<Mode>("structured");
  const [form, setForm] = useState<Form>(DEFAULT_FORM);
  const [text, setText] = useState("");
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [msds, setMsds] = useState<MsdsState>({ status: "idle" });
  const [drag, setDrag] = useState(false);
  const [saved, setSaved] = useState<SavedProduct[]>([]);
  const [justSaved, setJustSaved] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  // On mount: load the user's owner-scoped saved products + apply their preference
  // defaults (origin / mode / destination). Also honor a ?saved=<id> deep-link (the
  // "Use in new check" link from Settings) by pre-filling the whole form from it.
  useEffect(() => {
    let alive = true;
    getSettingsAction()
      .then((s) => {
        if (!alive) return;
        setSaved(s.savedProducts);
        const wanted = new URLSearchParams(window.location.search).get("saved");
        if (wanted) {
          const sp = s.savedProducts.find((p) => p.id === wanted);
          if (sp) {
            setForm(profileToForm(sp.profile));
            setTouched({});
            setMode("structured");
            return;
          }
        }
        // apply preference defaults (validated against the intake's own option lists)
        const p = s.preferences;
        setForm((f) => ({
          ...f,
          origin: p.defaultOrigin && ORIGINS.some((o) => o.value === p.defaultOrigin) ? p.defaultOrigin : f.origin,
          mode: p.defaultMode && MODES.some((m) => m[0] === p.defaultMode) ? p.defaultMode : f.mode,
          dest:
            p.defaultDestinations[0] && DESTINATIONS.some((d) => d.value === p.defaultDestinations[0])
              ? p.defaultDestinations[0]
              : f.dest,
        }));
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const set = (patch: Partial<Form>) => {
    setForm((f) => ({ ...f, ...patch }));
    setJustSaved(false);
  };
  const mark = (k: string) => setTouched((t) => ({ ...t, [k]: true }));

  const batteryPresent = form.chemistry !== "none";
  const dutySupported = ORIGINS.some((o) => o.value === form.origin) && form.dest === "DE";

  // ---- inline validation ----------------------------------------------------
  const errors = useMemo(() => {
    const e: Partial<Record<keyof Form, string>> = {};
    if (!form.name.trim()) e.name = "Product name is required";
    if (batteryPresent) {
      if (!(form.whPerCell > 0)) e.whPerCell = "Must be greater than 0";
      else if (form.whPerCell > 1000) e.whPerCell = "That looks too high (max 1000)";
      if (!Number.isInteger(form.cells) || form.cells < 1) e.cells = "At least 1 cell";
      else if (form.cells > 100000) e.cells = "That looks too high";
    }
    if (Number.isNaN(form.value) || form.value < 0) e.value = "Cannot be negative";
    if (!form.consignee.trim()) e.consignee = "Consignee is required";
    return e;
  }, [form, batteryPresent]);

  const structuredValid = Object.keys(errors).length === 0;
  const err = (k: keyof Form) => (touched[k] ? errors[k] : undefined);

  const canSubmit = !running && (mode === "free" ? text.trim().length > 0 : structuredValid);

  const submit = () => {
    if (mode === "free") onSubmit({ text });
    else onSubmit({ profile: buildProfile(form) });
  };

  // ---- MSDS upload ----------------------------------------------------------
  const onFile = async (file: File | undefined) => {
    if (!file) return;
    setMsds({ status: "loading" });
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`${API}/ingest-msds`, { method: "POST", headers: { ...SKIP }, body: fd });
      const data = await res.json();
      if (data.error) {
        setMsds({ status: "error", error: data.error });
        return;
      }
      const ex = data.extracted as MsdsExtract;
      setMsds({ status: "done", data: ex });
      // Pre-fill the structured form and switch to it for review/correction.
      setForm((f) => ({
        ...f,
        chemistry: ex.chemistry ? (ex.chemistry.toLowerCase().includes("metal") ? "li-metal" : "li-ion") : f.chemistry,
        config: ex.config ?? f.config,
        whPerCell: ex.wh ?? f.whPerCell,
        cells: ex.cells ?? f.cells,
        name: f.name.trim() ? f.name : "Lithium battery shipment",
      }));
      setMode("structured");
    } catch (e) {
      setMsds({ status: "error", error: String(e) });
    }
  };

  // ---- saved products -------------------------------------------------------
  const saveCurrent = async () => {
    const name = form.name.trim();
    if (!name) return;
    const profile = buildProfile(form);
    const res = await saveProduct(name, profile);
    if (res.ok && res.id) {
      const entry: SavedProduct = { id: res.id, name, profile };
      // mirror the server dedupe-by-name + newest-first ordering
      setSaved((cur) => [entry, ...cur.filter((s) => s.name.toLowerCase() !== name.toLowerCase())].slice(0, 30));
      setJustSaved(true);
    }
  };
  const loadSaved = (s: SavedProduct) => {
    setForm(profileToForm(s.profile));
    setTouched({});
    setMode("structured");
    setJustSaved(false);
  };
  const deleteSaved = async (id: string) => {
    setSaved((cur) => cur.filter((s) => s.id !== id)); // optimistic
    await deleteProduct(id);
  };

  return (
    <div className="flex flex-col gap-4">
      {/* -------- segmented mode control -------- */}
      <div className="grid grid-cols-3 gap-1 p-1 rounded-lg" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
        {([
          ["structured", "Structured"],
          ["free", "Free text"],
          ["msds", "Upload MSDS"],
        ] as const).map(([m, label]) => (
          <button
            key={m}
            onClick={() => setMode(m)}
            className="py-1.5 rounded-md text-[12px] font-medium transition-colors"
            style={{ background: mode === m ? "var(--accent)" : "transparent", color: mode === m ? "var(--on-accent)" : "var(--muted)" }}
          >
            {label}
          </button>
        ))}
      </div>

      {/* -------- saved products (optional convenience) -------- */}
      {saved.length > 0 && mode !== "free" && (
        <div>
          <div className="text-[10px] uppercase tracking-widest mb-1.5" style={{ color: "var(--muted)" }}>saved products</div>
          <div className="flex flex-wrap gap-1.5">
            {saved.map((s) => (
              <span key={s.id} className="group inline-flex items-center gap-1 rounded-full pl-2.5 pr-1 py-1 text-[11px]" style={{ border: "1px solid var(--line-2)", background: "var(--panel-2)" }}>
                <button onClick={() => loadSaved(s)} className="max-w-[120px] truncate" style={{ color: "var(--text)" }} title={`Load "${s.name}"`}>
                  {s.name}
                </button>
                <button onClick={() => deleteSaved(s.id)} className="w-4 h-4 leading-none rounded-full" style={{ color: "var(--muted)" }} title="Remove">
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* ============================ STRUCTURED ============================ */}
      {mode === "structured" && (
        <div className="flex flex-col gap-3">
          {msds.status === "done" && msds.data && (
            <MsdsCard data={msds.data} onDismiss={() => setMsds({ status: "idle" })} />
          )}

          <Field label="Product name" error={err("name")}>
            <input
              value={form.name}
              onChange={(e) => set({ name: e.target.value })}
              onBlur={() => mark("name")}
              placeholder="e.g. AI wearable pendant"
              className={inputCls(err("name"))}
              style={INPUT_STYLE}
            />
          </Field>

          <Field label="Short description (optional)">
            <input
              value={form.description}
              onChange={(e) => set({ description: e.target.value })}
              placeholder="e.g. BLE pendant, rechargeable, retail-boxed"
              className={inputCls()}
              style={INPUT_STYLE}
            />
          </Field>

          {/* battery */}
          <SectionLabel>Battery</SectionLabel>
          <div className="grid grid-cols-2 gap-2.5">
            <Field label="Chemistry"><Select value={form.chemistry} onChange={(v) => set({ chemistry: v })} options={CHEMS} /></Field>
            <Field label="Configuration">
              <Select value={form.config} onChange={(v) => set({ config: v })} options={CONFIGS} disabled={!batteryPresent} />
            </Field>
          </div>
          {batteryPresent ? (
            <>
              <div className="grid grid-cols-2 gap-2.5">
                <Field label="Wh per cell" error={err("whPerCell")}>
                  <input type="number" step="0.001" min="0" value={numVal(form.whPerCell)} onChange={(e) => set({ whPerCell: Number(e.target.value) })} onBlur={() => mark("whPerCell")} className={inputCls(err("whPerCell"))} style={INPUT_STYLE} />
                </Field>
                <Field label="Cell count" error={err("cells")}>
                  <input type="number" min="1" step="1" value={numVal(form.cells)} onChange={(e) => set({ cells: Number(e.target.value) })} onBlur={() => mark("cells")} className={inputCls(err("cells"))} style={INPUT_STYLE} />
                </Field>
              </div>
              <Field label={`State of charge — ${form.soc}%`}>
                <input type="range" min={0} max={100} value={form.soc} onChange={(e) => set({ soc: Number(e.target.value) })} className="w-full" style={{ accentColor: form.soc > 30 ? "var(--warn)" : "var(--accent)" }} />
              </Field>
              <div className="text-[10px] font-mono" style={{ color: "var(--muted)" }}>
                → wh_total = {whTotal(form)} Wh · built directly, no planner call
              </div>
            </>
          ) : (
            <div className="text-[11px] rounded-md px-2.5 py-1.5" style={{ color: "var(--muted)", border: "1px solid var(--line)", background: "var(--panel-2)" }}>
              No battery — dangerous-goods checks skipped for this shipment.
            </div>
          )}

          {/* shipment */}
          <SectionLabel>Shipment</SectionLabel>
          <div className="grid grid-cols-2 gap-2.5">
            <Field label="Origin"><Combobox value={form.origin} onChange={(v) => set({ origin: v })} options={ORIGINS} placeholder="Origin…" /></Field>
            <Field label="Destination"><Combobox value={form.dest} onChange={(v) => set({ dest: v })} options={DESTINATIONS} placeholder="Destination…" /></Field>
          </div>
          <Field label="Transport mode">
            <div className="grid grid-cols-4 gap-1 p-1 rounded-md" style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}>
              {MODES.map(([v, l]) => (
                <button key={v} onClick={() => set({ mode: v })} className="py-1 rounded text-[11px] font-medium transition-colors" style={{ background: form.mode === v ? "var(--accent)" : "transparent", color: form.mode === v ? "var(--on-accent)" : "var(--muted)" }}>
                  {l}
                </button>
              ))}
            </div>
          </Field>
          <Field label="Declared value (USD)" error={err("value")}>
            <input type="number" min="0" step="1" value={numVal(form.value)} onChange={(e) => set({ value: Number(e.target.value) })} onBlur={() => mark("value")} className={inputCls(err("value"))} style={INPUT_STYLE} />
          </Field>
          {!dutySupported && (
            <div className="text-[10px] rounded-md px-2 py-1.5 flex items-start gap-1.5" style={{ color: "var(--warn)", border: "1px solid rgba(255,182,77,0.3)", background: "rgba(255,182,77,0.05)" }}>
              <span>ⓘ</span>
              <span>Duty/VAT is computed for EU-import lanes (→ Germany). Other destinations still get classification, dangerous-goods and screening; duty shows as an unsupported lane.</span>
            </div>
          )}

          <Field label="Consignee" error={err("consignee")}>
            <input value={form.consignee} onChange={(e) => set({ consignee: e.target.value })} onBlur={() => mark("consignee")} placeholder="e.g. Meridian Retail GmbH" className={inputCls(err("consignee"))} style={INPUT_STYLE} />
          </Field>
          <div className="text-[10px] flex items-center gap-1.5 -mt-1" style={{ color: "var(--muted)" }}>
            <span style={{ color: "var(--warn)" }}>◎</span> Screened live against sanctions / restricted-party lists.
          </div>

          {/* save product */}
          <button
            onClick={saveCurrent}
            disabled={!form.name.trim()}
            className="self-start text-[11px] px-2.5 py-1 rounded-md transition-colors"
            style={{ color: form.name.trim() ? "var(--accent)" : "var(--muted)", border: `1px solid ${form.name.trim() ? "var(--line-2)" : "var(--line)"}`, cursor: form.name.trim() ? "pointer" : "not-allowed" }}
          >
            {justSaved ? "✓ Saved" : "＋ Save this product"}
          </button>
        </div>
      )}

      {/* ============================ FREE TEXT ============================ */}
      {mode === "free" && (
        <div className="flex flex-col gap-2.5">
          {needsInput && (
            <div className="rounded-md px-3 py-2.5 banner-drop" style={{ border: "1px solid var(--warn)", background: "rgba(255,182,77,0.06)" }}>
              <div className="text-[11px] uppercase tracking-widest mb-1" style={{ color: "var(--warn)" }}>A few more details</div>
              <div className="text-[12.5px] leading-relaxed" style={{ color: "var(--text)" }}>{cleanQuestion(needsInput)}</div>
              <button onClick={() => setMode("structured")} className="mt-2 text-[11px] px-2 py-1 rounded" style={{ color: "var(--accent)", border: "1px solid var(--line-2)" }}>
                Fill the structured form instead →
              </button>
            </div>
          )}
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Describe your shipment in plain English — the product, its battery (chemistry, configuration, watt-hours, cells, state of charge), the route, declared value, and the consignee."
            className="w-full h-44 rounded-md p-3 font-mono text-[12px] leading-relaxed outline-none resize-none"
            style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)", color: "var(--text)" }}
          />
          <div className="text-[10px]" style={{ color: "var(--muted)" }}>
            The planner reads this and asks for anything required that&apos;s missing — it never guesses.
          </div>
        </div>
      )}

      {/* ============================ UPLOAD MSDS ============================ */}
      {mode === "msds" && (
        <div className="flex flex-col gap-2.5">
          <input ref={fileRef} type="file" accept="application/pdf,.pdf" className="hidden" onChange={(e) => { onFile(e.target.files?.[0]); e.currentTarget.value = ""; }} />
          <div
            onClick={() => fileRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
            onDragLeave={(e) => { e.preventDefault(); setDrag(false); }}
            onDrop={(e) => { e.preventDefault(); setDrag(false); onFile(e.dataTransfer.files?.[0]); }}
            className="rounded-lg px-4 py-8 text-center cursor-pointer transition-colors"
            style={{ border: `1.5px dashed ${drag ? "var(--accent)" : "var(--line-2)"}`, background: drag ? "rgba(89, 128, 166,0.06)" : "var(--panel-2)" }}
          >
            {msds.status === "loading" ? (
              <span className="text-[12px] blink" style={{ color: "var(--accent)" }}>extracting battery specs from PDF…</span>
            ) : (
              <>
                <div className="text-[26px] mb-1">📄</div>
                <div className="text-[13px]" style={{ color: "var(--text)" }}>Drop an MSDS / battery spec sheet</div>
                <div className="text-[11px] mt-1" style={{ color: "var(--muted)" }}>PDF · we extract the battery block and pre-fill the form for review</div>
              </>
            )}
          </div>

          {msds.status === "error" && (
            <div className="text-[11px] rounded-md px-2.5 py-2" style={{ color: "var(--danger)", border: "1px solid var(--danger)", background: "rgba(255,77,77,0.06)" }}>
              Couldn&apos;t read that PDF: {msds.error}
            </div>
          )}
          {msds.status === "done" && (
            <div className="text-[11px] rounded-md px-2.5 py-2" style={{ color: "var(--accent)", border: "1px solid var(--line-2)", background: "rgba(89, 128, 166,0.05)" }}>
              ✓ Extracted — switched to the structured form. Review the battery fields, add route / consignee / value, then run.
            </div>
          )}
        </div>
      )}

      {/* -------- run -------- */}
      <button
        onClick={submit}
        disabled={!canSubmit}
        className="rounded-md py-2.5 font-semibold tracking-wide transition-colors"
        style={{ background: canSubmit ? "var(--accent)" : "var(--panel-2)", color: canSubmit ? "var(--on-accent)" : "var(--muted)", border: `1px solid ${canSubmit ? "var(--accent)" : "var(--line-2)"}`, cursor: canSubmit ? "pointer" : "not-allowed" }}
      >
        {running ? "Running…" : submitLabel}
      </button>
      {mode !== "free" && !structuredValid && !running && (
        <div className="text-[10.5px] -mt-2" style={{ color: "var(--muted)" }}>
          Complete the required fields (product name, consignee{batteryPresent ? ", battery Wh & cell count" : ""}) to run.
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------- primitives --- */
const INPUT_STYLE = { background: "var(--panel-2)", border: "1px solid var(--line-2)", color: "var(--text)" } as const;
const inputCls = (error?: string) =>
  `w-full rounded-md px-2 py-1.5 text-[12px] outline-none ${error ? "ring-1" : ""}`;
const numVal = (n: number) => (Number.isNaN(n) ? "" : n);

function Field({ label, error, children }: { label: string; error?: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>{label}</span>
      {children}
      {error && <span className="text-[10px]" style={{ color: "var(--danger)" }}>{error}</span>}
    </label>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 mt-1">
      <span className="text-[10px] uppercase tracking-[0.2em] font-semibold" style={{ color: "var(--mono)" }}>{children}</span>
      <span className="flex-1 h-px" style={{ background: "var(--line)" }} />
    </div>
  );
}

function Select({ value, onChange, options, disabled }: { value: string; onChange: (v: string) => void; options: string[][]; disabled?: boolean }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled} className="w-full rounded-md px-2 py-1.5 text-[12px] outline-none" style={{ ...INPUT_STYLE, opacity: disabled ? 0.5 : 1 }}>
      {options.map(([v, l]) => (
        <option key={v} value={v} style={{ background: "var(--panel-2)" }}>{l}</option>
      ))}
    </select>
  );
}

function Combobox({ value, onChange, options, placeholder }: { value: string; onChange: (v: string) => void; options: Country[]; placeholder: string }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const sel = options.find((o) => o.value === value);
  const filtered = options.filter((o) => `${o.label} ${o.value}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen((o) => !o)} className="w-full flex items-center justify-between rounded-md px-2 py-1.5 text-[12px] outline-none" style={INPUT_STYLE}>
        <span style={{ color: sel ? "var(--text)" : "var(--muted)" }}>{sel ? `${sel.flag} ${sel.label}` : placeholder}</span>
        <span style={{ color: "var(--muted)" }}>▾</span>
      </button>
      {open && (
        <div className="absolute z-30 mt-1 w-full rounded-md overflow-hidden banner-drop" style={{ background: "var(--panel)", border: "1px solid var(--line-2)", boxShadow: "0 12px 30px rgba(0,0,0,0.6)" }}>
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search country…"
            className="w-full px-2.5 py-1.5 text-[12px] outline-none border-b"
            style={{ background: "var(--panel-2)", color: "var(--text)", borderColor: "var(--line)" }}
          />
          <div className="max-h-48 overflow-y-auto py-1">
            {filtered.map((o) => (
              <button
                key={o.value}
                onClick={() => { onChange(o.value); setOpen(false); setQ(""); }}
                className="w-full text-left flex items-center gap-2 px-2.5 py-1.5 text-[12px]"
                style={{ background: o.value === value ? "rgba(89, 128, 166,0.08)" : "transparent", color: "var(--text)" }}
              >
                <span>{o.flag}</span>
                <span className="flex-1">{o.label}</span>
                <span className="font-mono text-[10px]" style={{ color: "var(--muted)" }}>{o.value}</span>
              </button>
            ))}
            {filtered.length === 0 && <div className="px-2.5 py-2 text-[11px]" style={{ color: "var(--muted)" }}>no match</div>}
          </div>
        </div>
      )}
    </div>
  );
}

function MsdsCard({ data, onDismiss }: { data: MsdsExtract; onDismiss: () => void }) {
  return (
    <div className="rounded-md px-3 py-2.5" style={{ border: "1px solid var(--accent)", background: "rgba(89, 128, 166,0.06)" }}>
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[10px] uppercase tracking-widest" style={{ color: "var(--accent)" }}>extracted from your MSDS</span>
        <button onClick={onDismiss} className="text-[14px] leading-none" style={{ color: "var(--muted)" }}>×</button>
      </div>
      <div className="text-[12px] font-mono leading-relaxed" style={{ color: "var(--text)" }}>
        {data.chemistry ?? "—"} · {data.wh ?? "—"} Wh/cell · {data.cells ?? "—"} cells · {data.config ?? "—"}
        <br />
        UN38.3:{" "}
        {data.un38_3 === true ? (
          <span style={{ color: "var(--accent)" }}>✓ passed</span>
        ) : data.un38_3 === false ? (
          <span style={{ color: "var(--danger)" }}>✗ not passed</span>
        ) : (
          <span style={{ color: "var(--muted)" }}>not stated</span>
        )}
      </div>
      <div className="text-[10px] mt-1.5" style={{ color: "var(--muted)" }}>Review the fields below, then complete route / consignee / value.</div>
    </div>
  );
}
