"use client";

import { useState } from "react";
import { savePreferences } from "@/lib/settings-actions";
import { ORIGINS, MODES, DESTS } from "@/lib/intake-options";
import type { Preferences } from "@/lib/user-settings";

/**
 * Preferences form. Sets per-user defaults (origin, transport mode, destinations)
 * that pre-fill the new-check / feasibility intake. Persists via a server action to
 * the user's Clerk publicMetadata.
 */
export default function PreferencesForm({ initial }: { initial: Preferences }) {
  const [origin, setOrigin] = useState(initial.defaultOrigin);
  const [mode, setMode] = useState(initial.defaultMode);
  const [dests, setDests] = useState<string[]>(initial.defaultDestinations);
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [error, setError] = useState("");

  const toggleDest = (d: string) => {
    setStatus("idle");
    setDests((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]));
  };

  const save = async () => {
    setStatus("saving");
    const res = await savePreferences({ defaultOrigin: origin, defaultMode: mode, defaultDestinations: dests });
    if (res.ok) setStatus("saved");
    else {
      setError(res.error ?? "Could not save");
      setStatus("error");
    }
  };

  return (
    <div
      className="rounded-xl px-5 py-5"
      style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Default origin">
          <select
            value={origin}
            onChange={(e) => {
              setOrigin(e.target.value);
              setStatus("idle");
            }}
            className={SELECT}
            style={SELECT_STYLE}
          >
            <option value="">No default</option>
            {ORIGINS.map(([v, l]) => (
              <option key={v} value={v} style={{ background: "var(--panel)" }}>
                {l}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Default transport mode">
          <select
            value={mode}
            onChange={(e) => {
              setMode(e.target.value);
              setStatus("idle");
            }}
            className={SELECT}
            style={SELECT_STYLE}
          >
            <option value="">No default</option>
            {MODES.map(([v, l]) => (
              <option key={v} value={v} style={{ background: "var(--panel)" }}>
                {l}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <div className="mt-5">
        <div className="mb-2 text-[10px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>
          Destinations you care about (optional)
        </div>
        <div className="flex flex-wrap gap-2">
          {DESTS.map(([v]) => {
            const on = dests.includes(v);
            return (
              <button
                key={v}
                onClick={() => toggleDest(v)}
                className="rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors"
                style={{
                  color: on ? "var(--on-accent)" : "var(--mono)",
                  background: on ? "var(--accent)" : "transparent",
                  border: `1px solid ${on ? "var(--accent)" : "var(--line-2)"}`,
                }}
              >
                {v}
              </button>
            );
          })}
        </div>
        <p className="mt-2 text-[12px]" style={{ color: "var(--muted)" }}>
          The first destination pre-fills new checks; all are quick picks in the intake.
        </p>
      </div>

      <div className="mt-5 flex items-center gap-3">
        <button
          onClick={save}
          disabled={status === "saving"}
          className="rounded-lg px-5 py-2.5 text-[13px] font-semibold transition-transform hover:scale-[1.02]"
          style={{ background: "var(--accent)", color: "var(--on-accent)", opacity: status === "saving" ? 0.6 : 1 }}
        >
          {status === "saving" ? "Saving…" : "Save preferences"}
        </button>
        {status === "saved" && (
          <span className="text-[12.5px]" style={{ color: "var(--accent)" }}>
            ✓ Saved — new checks will use these defaults.
          </span>
        )}
        {status === "error" && (
          <span className="text-[12.5px]" style={{ color: "var(--danger)" }}>
            {error}
          </span>
        )}
      </div>
    </div>
  );
}

const SELECT = "w-full rounded-lg px-3 py-2.5 text-[13px] outline-none";
const SELECT_STYLE = { background: "var(--panel-2)", border: "1px solid var(--line-2)", color: "var(--text)" } as const;

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[10px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>
        {label}
      </span>
      {children}
    </label>
  );
}
