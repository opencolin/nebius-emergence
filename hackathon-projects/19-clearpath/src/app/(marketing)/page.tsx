"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { clerkEnabled, AFTER_AUTH_URL, SIGN_IN_URL, SIGN_UP_URL } from "@/lib/auth";
import { LogoMark } from "@/components/logo";

/* ============================================================================
 * ClearPath landing — "THE INSTRUMENT".
 *
 * Trade compliance is where the law meets the machine, so the page is built as a
 * piece of engineering apparatus. Two voices carry it: Instrument Serif (the
 * record / the law) and IBM Plex Mono (the machine / the audit log), on the steel
 * blueprint ground. One orchestrated page-load draws the masthead rule, rises the
 * headline line-by-line, and streams the instrument's reading like the real feed.
 * ========================================================================== */

const PRIMARY = clerkEnabled ? SIGN_UP_URL : AFTER_AUTH_URL;
const PRIMARY_LABEL = clerkEnabled ? "Run your first check" : "Open the app";

const SERIF = "var(--font-display)";
const MONO = "var(--font-mono-face)";
const COND = "var(--font-heading)";

export default function LandingPage() {
  return (
    <div className="landing instrument-ground relative" style={{ color: "var(--text)" }}>
      <Masthead />
      <Hero />
      <Figures />
      <TrustModel />
      <Rules />
      <Quote />
      <SignUp />
      <Footer />
    </div>
  );
}

/* ------------------------------------------------------------------ masthead */
function Masthead() {
  const [solid, setSolid] = useState(false);
  useEffect(() => {
    const root = document.querySelector(".landing");
    if (!root) return;
    const onScroll = () => setSolid(root.scrollTop > 12);
    root.addEventListener("scroll", onScroll, { passive: true });
    return () => root.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className="sticky top-0 z-40 transition-colors duration-300"
      style={{
        background: solid ? "color-mix(in srgb, var(--bg) 80%, transparent)" : "transparent",
        backdropFilter: solid ? "blur(10px) saturate(1.2)" : "none",
        borderBottom: `1px solid ${solid ? "var(--line)" : "transparent"}`,
      }}
    >
      {/* measurement ruler edge */}
      <div
        className="inst-fade"
        style={{
          height: 7,
          animationDelay: "0.05s",
          backgroundImage:
            "repeating-linear-gradient(90deg, color-mix(in srgb, var(--text) 20%, transparent) 0 1px, transparent 1px 13px)",
          maskImage: "linear-gradient(90deg, transparent, #000 6%, #000 94%, transparent)",
          WebkitMaskImage: "linear-gradient(90deg, transparent, #000 6%, #000 94%, transparent)",
        }}
      />
      <div className="mx-auto flex h-14 max-w-[1180px] items-center gap-6 px-5 sm:px-8">
        <Link href="/" className="flex items-center gap-2.5" style={{ color: "var(--text)" }}>
          <LogoMark size={22} dot="var(--accent)" title="ClearPath" />
          <span className="text-[13px]" style={{ fontFamily: MONO, fontWeight: 600, letterSpacing: "0.34em" }}>
            CLEARPATH
          </span>
        </Link>

        <nav
          className="ml-auto hidden items-center gap-7 md:flex"
          style={{ fontFamily: MONO, fontSize: 11.5, letterSpacing: "0.12em", color: "var(--muted)" }}
        >
          <a href="#trust" className="uppercase transition-colors hover:text-[var(--text)]">Method</a>
          <a href="#rules" className="uppercase transition-colors hover:text-[var(--text)]">Coverage</a>
          {clerkEnabled && (
            <Link href={SIGN_IN_URL} className="uppercase transition-colors hover:text-[var(--text)]">
              Sign in
            </Link>
          )}
        </nav>

        <Link
          href={PRIMARY}
          className="md:ml-0 ml-auto inline-flex items-center gap-2 px-4 py-2 text-[12.5px] font-semibold transition-transform hover:-translate-y-px"
          style={{ background: "var(--accent)", color: "var(--on-accent)", fontFamily: COND, letterSpacing: "0.04em", textTransform: "uppercase" }}
        >
          {clerkEnabled ? "Run a check" : "Open app"}
        </Link>
      </div>
    </header>
  );
}

/* ---------------------------------------------------------------------- hero */
const READING: { n: string; tag: string; text: string; conf?: string; tone?: string }[] = [
  { n: "01", tag: "PLAN", text: "planner · Llama-3.3 drafts a 4-step audit", tone: "var(--accent-700)" },
  { n: "02", tag: "CLASS", text: "classifier · Qwen2.5 → HS 8507.60.0020", conf: "0.94", tone: "var(--accent-700)" },
  { n: "03", tag: "D.G.", text: "UN 3480 · lithium-ion · Class 9", tone: "var(--warn)" },
  { n: "04", tag: "DUTY", text: "MFN 3.4% · landed est. $1,190", tone: "var(--muted)" },
  { n: "05", tag: "SCREEN", text: "CSL live → 0 restricted-party hits", tone: "var(--ok)" },
  { n: "06", tag: "VERIFY", text: "DeepSeek → 3 of 3 citations supported", tone: "var(--accent-700)" },
  { n: "07", tag: "GATE", text: "policy_gate · deterministic → APPROVE", tone: "var(--ok)" },
];
const ROW_BASE = 0.95;
const ROW_STEP = 0.135;
const STAMP_AT = ROW_BASE + READING.length * ROW_STEP + 0.15;

function Hero() {
  return (
    <section className="relative mx-auto max-w-[1180px] px-5 pb-24 pt-14 sm:px-8 sm:pt-20">
      <div className="grid items-center gap-x-16 gap-y-14 lg:grid-cols-[1.02fr_0.98fr]">
        {/* left — the argument */}
        <div>
          <div
            className="inst-fade flex items-center gap-3"
            style={{ animationDelay: "0.15s", fontFamily: MONO, fontSize: 11, letterSpacing: "0.18em", color: "var(--muted)" }}
          >
            <span className="inst-led inline-block h-1.5 w-1.5" style={{ background: "var(--accent)" }} />
            <span className="uppercase">Verified trade-compliance instrument</span>
          </div>

          <h1 className="mt-6" style={{ fontFamily: SERIF, fontWeight: 400, fontSize: "clamp(52px, 7.4vw, 92px)", lineHeight: 0.98, letterSpacing: "-0.01em" }}>
            <span className="inst-rise block" style={{ animationDelay: "0.28s" }}>AI proposes.</span>
            <span className="inst-rise block" style={{ animationDelay: "0.44s" }}>
              Rules{" "}
              <span style={{ fontStyle: "italic", color: "var(--accent-700)" }}>decide.</span>
            </span>
          </h1>

          <p className="inst-rise mt-7 max-w-[52ch] text-[16px] leading-[1.62]" style={{ animationDelay: "0.64s", color: "color-mix(in srgb, var(--text) 82%, transparent)" }}>
            ClearPath rules on goods that cross borders with lithium inside — can it
            legally ship, and which carriers will carry it. Every answer is cited to
            the regulation, re-derived by an independent pass, and sealed in a
            tamper-evident log. <span style={{ color: "var(--text)", fontWeight: 500 }}>A record you can put your name on in front of a regulator.</span>
          </p>

          <div className="inst-rise mt-9 flex flex-wrap items-center gap-3" style={{ animationDelay: "0.82s" }}>
            <Link
              href={PRIMARY}
              className="group inline-flex items-center gap-2.5 px-6 py-3.5 text-[13.5px] font-semibold transition-transform hover:-translate-y-px"
              style={{ background: "var(--accent)", color: "var(--on-accent)", fontFamily: COND, letterSpacing: "0.05em", textTransform: "uppercase", boxShadow: "0 6px 22px -8px color-mix(in srgb, var(--accent) 70%, transparent)" }}
            >
              {PRIMARY_LABEL}
              <span className="transition-transform group-hover:translate-x-1">→</span>
            </Link>
            <a
              href="#trust"
              className="inline-flex items-center px-6 py-3.5 text-[13.5px] font-semibold transition-colors hover:bg-[color-mix(in_srgb,var(--text)_5%,transparent)]"
              style={{ border: "1px solid var(--line-2)", color: "var(--text)", fontFamily: COND, letterSpacing: "0.05em", textTransform: "uppercase" }}
            >
              Read the method
            </a>
          </div>

          <div
            className="inst-fade mt-10 flex flex-wrap gap-x-7 gap-y-2"
            style={{ animationDelay: "1s", fontFamily: MONO, fontSize: 11, letterSpacing: "0.04em", color: "var(--muted)" }}
          >
            <span>rule set v2026.07</span>
            <span>IATA DGR 67th ed.</span>
            <span>HTSUS rev. 14</span>
            <span>records sealed hourly</span>
          </div>
        </div>

        {/* right — the instrument reading */}
        <InstrumentPanel />
      </div>
    </section>
  );
}

function InstrumentPanel() {
  return (
    <div
      className="inst-fade blueprint relative"
      style={{
        animationDelay: "0.5s",
        background: "color-mix(in srgb, var(--panel) 92%, var(--bg))",
        border: "1px solid var(--line-2)",
        boxShadow: "0 26px 60px -30px color-mix(in srgb, #2b2b2d 55%, transparent)",
      }}
    >
      {/* header */}
      <div className="flex items-center gap-3 border-b px-5 py-3.5" style={{ borderColor: "var(--line)" }}>
        <span style={{ fontFamily: COND, fontWeight: 600, letterSpacing: "0.08em", textTransform: "uppercase", fontSize: 13 }}>
          Reading
        </span>
        <span style={{ fontFamily: MONO, fontSize: 11, color: "var(--muted)" }}>
          lithium battery pack → 🇩🇪 DE
        </span>
        <span className="ml-auto inline-flex items-center gap-1.5" style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: "0.1em", color: "var(--accent-700)" }}>
          <span className="inst-led inline-block h-1.5 w-1.5" style={{ background: "var(--accent)" }} />
          LIVE
        </span>
      </div>

      {/* readout with coordinate gutter + survey scan */}
      <div className="relative overflow-hidden px-1.5 py-3" style={{ minHeight: 316 }}>
        <div
          className="inst-scan pointer-events-none absolute inset-x-0 top-0 h-16"
          style={{ background: "linear-gradient(180deg, transparent, color-mix(in srgb, var(--accent) 12%, transparent), transparent)" }}
        />
        {READING.map((r, i) => (
          <div
            key={r.n}
            className="inst-rise-sm relative flex items-baseline gap-3 px-3.5 py-[7px]"
            style={{ animationDelay: `${ROW_BASE + i * ROW_STEP}s` }}
          >
            <span style={{ fontFamily: MONO, fontSize: 11, color: "var(--line-2)", width: 20 }}>{r.n}</span>
            <span
              className="shrink-0 text-center"
              style={{ fontFamily: MONO, fontSize: 10, letterSpacing: "0.06em", color: r.tone, width: 54, border: `1px solid color-mix(in srgb, ${r.tone} 40%, transparent)`, padding: "1px 0" }}
            >
              {r.tag}
            </span>
            <span style={{ fontFamily: MONO, fontSize: 12.5, color: "color-mix(in srgb, var(--text) 90%, transparent)" }}>
              {r.text}
            </span>
            {r.conf && (
              <span className="ml-auto" style={{ fontFamily: MONO, fontSize: 11, color: "var(--muted)" }}>
                conf {r.conf}
              </span>
            )}
          </div>
        ))}
        {/* caret */}
        <div className="flex items-center gap-3 px-3.5 pt-1" style={{ fontFamily: MONO, fontSize: 12.5 }}>
          <span style={{ width: 20 }} />
          <span className="inst-fade" style={{ animationDelay: `${STAMP_AT}s`, color: "var(--muted)" }}>
            reading complete
          </span>
          <span className="inst-caret" style={{ color: "var(--accent)" }}>▋</span>
        </div>
      </div>

      {/* verdict footer + wax-seal stamp */}
      <div className="flex items-center justify-between border-t px-5 py-3.5" style={{ borderColor: "var(--line)", background: "var(--ok-bg)" }}>
        <span style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: "0.08em", color: "color-mix(in srgb, var(--ok) 85%, var(--text))" }}>
          deterministic gate · final
        </span>
        <span
          className="inst-stamp inline-flex items-center gap-2 px-3 py-1"
          style={{ animationDelay: `${STAMP_AT}s`, border: "1.5px solid var(--ok-line)", color: "var(--ok)", fontFamily: COND, fontWeight: 600, letterSpacing: "0.14em", textTransform: "uppercase", fontSize: 14 }}
        >
          ✓ Approved · Sealed
        </span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------- figures */
const FIGS: { v: string; k: string }[] = [
  { v: "$300M", k: "One export-control fine, settled 2023" },
  { v: "$150", k: "What a broker charges to answer once" },
  { v: "31s", k: "Median time to a sealed verdict" },
  { v: "0", k: "Decisions made by AI alone" },
];
function Figures() {
  return (
    <section className="relative">
      <div style={{ background: "var(--accent-900)", color: "var(--on-accent)" }}>
        {/* faint blueprint grid over the steel band */}
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            backgroundImage:
              "linear-gradient(color-mix(in srgb, #fff 6%, transparent) 1px, transparent 1px), linear-gradient(90deg, color-mix(in srgb, #fff 6%, transparent) 1px, transparent 1px)",
            backgroundSize: "44px 44px, 44px 44px",
          }}
        />
        <div className="relative mx-auto grid max-w-[1180px] grid-cols-2 gap-y-10 px-5 py-16 sm:px-8 md:grid-cols-4">
          {FIGS.map((f) => (
            <div key={f.k}>
              <div style={{ fontFamily: SERIF, fontWeight: 400, fontSize: "clamp(44px,5vw,62px)", lineHeight: 1, letterSpacing: "-0.01em" }}>
                {f.v}
              </div>
              <div className="mt-3 max-w-[22ch]" style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: "0.06em", textTransform: "uppercase", color: "color-mix(in srgb, var(--on-accent) 58%, transparent)" }}>
                {f.k}
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* --------------------------------------------------------------- trust model */
const TRUST: { n: string; t: string; b: string }[] = [
  { n: "01", t: "Cited", b: "Every ruling names its source — packing instruction, tariff line, CFR section, down to the paragraph. If the citation and the answer disagree, the answer is wrong and the check fails." },
  { n: "02", t: "Verified", b: "The model reads the regulation; it never rules on it. A fixed, versioned rule set re-derives every verdict independently, and the two must match before anything reaches you." },
  { n: "03", t: "Sealed", b: "Every check lands in a hash-chained audit log: inputs, sources, rule version, verdict, timestamp. When a regulator asks why you shipped, you hand them the record — not a recollection." },
];
function TrustModel() {
  return (
    <Section id="trust" index="A" kicker="The trust model" title="Three properties, or it doesn't ship">
      <div className="grid gap-5 md:grid-cols-3">
        {TRUST.map((c) => (
          <div
            key={c.n}
            className="blueprint inst-lift relative p-6"
            style={{ background: "var(--panel)", border: "1px solid var(--line-2)" }}
          >
            <div className="flex items-baseline justify-between">
              <h3 style={{ fontFamily: COND, fontWeight: 600, fontSize: 25, textTransform: "uppercase", letterSpacing: "0.02em" }}>{c.t}</h3>
              <span style={{ fontFamily: MONO, fontSize: 11, color: "var(--accent-700)" }}>{c.n}</span>
            </div>
            <div className="my-4 h-px" style={{ background: "var(--line)" }} />
            <p className="text-[14px] leading-[1.62]" style={{ color: "color-mix(in srgb, var(--text) 74%, transparent)" }}>{c.b}</p>
          </div>
        ))}
      </div>
    </Section>
  );
}

/* --------------------------------------------------------------------- rules */
const REGIMES = ["IATA DGR", "ICAO TI", "ADR road", "49 CFR"];
function Rules() {
  return (
    <Section id="rules" index="B" kicker="What it rules on" title="Lithium is the hard case. Start there.">
      <div className="grid items-center gap-x-16 gap-y-10 lg:grid-cols-[1fr_0.9fr]">
        <p className="max-w-[54ch] text-[16px] leading-[1.64]" style={{ color: "color-mix(in srgb, var(--text) 80%, transparent)" }}>
          Wearables, medical devices, power tools, e-bikes — anything that ships with
          a cell inside crosses four regulatory regimes at once. ClearPath reads all
          of them, per shipment, and reconciles their verdicts so your engineers
          don&apos;t have to hold the whole rulebook in their heads.
        </p>
        <div className="blueprint relative p-6" style={{ background: "var(--panel)", border: "1px solid var(--line-2)" }}>
          <div style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: "0.1em", textTransform: "uppercase", color: "var(--muted)" }}>
            crossed per shipment
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {REGIMES.map((r) => (
              <div
                key={r}
                className="flex items-center gap-2.5 px-3 py-3"
                style={{ border: "1px solid var(--line)", background: "color-mix(in srgb, var(--accent) 4%, transparent)" }}
              >
                <span style={{ color: "var(--accent-700)" }}>✓</span>
                <span style={{ fontFamily: COND, fontWeight: 600, fontSize: 16, textTransform: "uppercase", letterSpacing: "0.02em" }}>{r}</span>
              </div>
            ))}
          </div>
          <div className="mt-4 h-px" style={{ background: "var(--line)" }} />
          <p className="mt-3 text-[12px] leading-[1.5]" style={{ fontFamily: MONO, color: "var(--muted)" }}>
            reconciled → one verdict, one landed cost, one carrier matrix.
          </p>
        </div>
      </div>
    </Section>
  );
}

/* --------------------------------------------------------------------- quote */
function Quote() {
  return (
    <section className="mx-auto max-w-[1180px] px-5 py-20 sm:px-8">
      <div className="blueprint relative px-8 py-14 sm:px-16" style={{ background: "var(--panel)", border: "1px solid var(--line-2)" }}>
        <blockquote className="max-w-[24ch]" style={{ fontFamily: SERIF, fontWeight: 400, fontStyle: "italic", fontSize: "clamp(28px,4vw,44px)", lineHeight: 1.08, letterSpacing: "-0.005em" }}>
          “The audit trail is the product. The verdict is just the last line of it.”
        </blockquote>
        <p className="mt-6" style={{ fontFamily: MONO, fontSize: 11.5, letterSpacing: "0.08em", textTransform: "uppercase", color: "var(--muted)" }}>
          — M. Halloran · director of trade compliance
        </p>
      </div>
    </section>
  );
}

/* -------------------------------------------------------------------- signup */
function SignUp() {
  return (
    <section className="mx-auto max-w-[1180px] px-5 pb-24 sm:px-8">
      <div className="relative overflow-hidden" style={{ background: "var(--accent-900)", color: "var(--on-accent)" }}>
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            backgroundImage:
              "radial-gradient(600px 300px at 85% -20%, color-mix(in srgb, var(--accent) 40%, transparent), transparent 70%), linear-gradient(color-mix(in srgb, #fff 6%, transparent) 1px, transparent 1px), linear-gradient(90deg, color-mix(in srgb, #fff 6%, transparent) 1px, transparent 1px)",
            backgroundSize: "100% 100%, 44px 44px, 44px 44px",
          }}
        />
        <div className="relative px-8 py-16 sm:px-16">
          <span style={{ fontFamily: MONO, fontSize: 11, letterSpacing: "0.14em", textTransform: "uppercase", color: "color-mix(in srgb, var(--on-accent) 60%, transparent)" }}>
            Your first ten checks are free
          </span>
          <h2 className="mt-4 max-w-[18ch]" style={{ fontFamily: SERIF, fontWeight: 400, fontSize: "clamp(36px,5vw,58px)", lineHeight: 1.02, letterSpacing: "-0.01em" }}>
            Run a real shipment. Read the record it produces.
          </h2>
          <p className="mt-5 max-w-[54ch] text-[15px] leading-[1.6]" style={{ color: "color-mix(in srgb, var(--on-accent) 78%, transparent)" }}>
            No demo call, no sales sequence — the record is the argument.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-3">
            <Link
              href={PRIMARY}
              className="group inline-flex items-center gap-2.5 px-7 py-3.5 text-[13.5px] font-semibold transition-transform hover:-translate-y-px"
              style={{ background: "var(--on-accent)", color: "var(--accent-900)", fontFamily: COND, letterSpacing: "0.05em", textTransform: "uppercase" }}
            >
              {clerkEnabled ? "Create account" : "Open the app"}
              <span className="transition-transform group-hover:translate-x-1">→</span>
            </Link>
            {clerkEnabled && (
              <Link
                href={SIGN_IN_URL}
                className="inline-flex items-center px-7 py-3.5 text-[13.5px] font-semibold"
                style={{ border: "1px solid color-mix(in srgb, var(--on-accent) 30%, transparent)", color: "var(--on-accent)", fontFamily: COND, letterSpacing: "0.05em", textTransform: "uppercase" }}
              >
                Sign in
              </Link>
            )}
          </div>
          {!clerkEnabled && (
            <p className="mt-6" style={{ fontFamily: MONO, fontSize: 11, color: "var(--warn)" }}>
              dev mode — add Clerk keys to .env.local to enable accounts
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

/* -------------------------------------------------------------------- footer */
function Footer() {
  return (
    <footer style={{ borderTop: "1px solid var(--line)" }}>
      <div className="mx-auto flex max-w-[1180px] flex-col gap-4 px-5 py-9 sm:flex-row sm:items-center sm:px-8">
        <div className="flex items-center gap-2.5" style={{ color: "var(--text)" }}>
          <LogoMark size={20} dot="var(--accent)" />
          <span style={{ fontFamily: MONO, fontWeight: 600, letterSpacing: "0.3em", fontSize: 12 }}>CLEARPATH</span>
        </div>
        <p className="sm:ml-auto" style={{ fontFamily: MONO, fontSize: 11, letterSpacing: "0.04em", color: "var(--muted)" }}>
          rule set v2026.07 · IATA DGR 67th ed. · HTSUS rev. 14 · not legal advice
        </p>
        <p style={{ fontFamily: MONO, fontSize: 11, color: "var(--muted)" }}>© 2026</p>
      </div>
    </footer>
  );
}

/* ---------------------------------------------------------------- primitives */
function Section({ id, index, kicker, title, children }: { id: string; index: string; kicker: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="mx-auto max-w-[1180px] px-5 py-20 sm:px-8">
      <div className="mb-9 flex items-end gap-4">
        <span
          className="grid h-9 w-9 place-items-center"
          style={{ border: "1px solid var(--accent)", color: "var(--accent-700)", fontFamily: MONO, fontSize: 13, fontWeight: 600 }}
        >
          {index}
        </span>
        <div>
          <div style={{ fontFamily: MONO, fontSize: 10.5, letterSpacing: "0.14em", textTransform: "uppercase", color: "var(--accent-700)" }}>{kicker}</div>
          <h2 className="mt-1.5" style={{ fontFamily: SERIF, fontWeight: 400, fontSize: "clamp(28px,3.6vw,42px)", lineHeight: 1.02, letterSpacing: "-0.01em" }}>{title}</h2>
        </div>
      </div>
      {children}
    </section>
  );
}
