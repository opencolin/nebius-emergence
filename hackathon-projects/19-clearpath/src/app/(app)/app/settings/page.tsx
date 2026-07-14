import Link from "next/link";
import { clerkEnabled } from "@/lib/auth";
import { getUserSettings } from "@/lib/user-settings";
import AccountSection from "@/components/settings/account-section";
import PreferencesForm from "@/components/settings/preferences-form";
import SavedProductsList from "@/components/settings/saved-products-list";

export const dynamic = "force-dynamic";

const APP_VERSION = "0.3.0";

export default async function SettingsPage() {
  const settings = await getUserSettings();

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl px-6 py-7">
        {/* ---------------- header ---------------- */}
        <div className="mb-1 text-[11px] font-mono uppercase tracking-[0.24em]" style={{ color: "var(--muted)" }}>
          Preferences
        </div>
        <h1 className="text-[24px] font-bold tracking-tight" style={{ color: "var(--text)" }}>
          Settings
        </h1>
        <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
          Manage your account, saved products, and the defaults applied to new checks.
        </p>

        {/* ---------------- account ---------------- */}
        <Section title="Account" subtitle="Your profile, managed by Clerk.">
          {clerkEnabled ? (
            <AccountSection />
          ) : (
            <div
              className="rounded-xl px-5 py-4 text-[13px] font-mono"
              style={{ border: "1px solid var(--line-2)", background: "var(--panel)", color: "var(--warn)" }}
            >
              Running in dev mode (no Clerk keys) — account management is unavailable.
            </div>
          )}
        </Section>

        {/* ---------------- saved products ---------------- */}
        <Section
          title="Saved products"
          subtitle="Products you've saved for quick reuse in a new compliance check."
        >
          <SavedProductsList initial={settings.savedProducts} />
        </Section>

        {/* ---------------- preferences ---------------- */}
        <Section
          title="Preferences"
          subtitle="Defaults that pre-fill the new-check and feasibility intake."
        >
          <PreferencesForm initial={settings.preferences} />
        </Section>

        {/* ---------------- about / data ---------------- */}
        <Section title="About & data" subtitle="Version, privacy, and your data.">
          <div
            className="flex flex-col gap-4 rounded-xl px-5 py-5"
            style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
          >
            <Row label="Version">
              <span className="font-mono text-[13px]" style={{ color: "var(--text)" }}>
                ClearPath v{APP_VERSION}
              </span>
            </Row>
            <Row label="Landing page">
              <Link href="/" className="text-[13px] font-medium" style={{ color: "var(--accent)" }}>
                clearpath.app →
              </Link>
            </Row>
            <Row label="Your data">
              <span className="text-[13px]" style={{ color: "var(--muted)" }}>
                Your checks and saved products are{" "}
                <span style={{ color: "var(--text)" }}>private to your account</span> — scoped to
                you server-side and never visible to other users.
              </span>
            </Row>
            <Row label="Export">
              {/* /app/history/export is a route handler that streams a CSV download, not a
                  page — a real browser navigation is required, so <Link> is wrong here. */}
              {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
              <a
                href="/app/history/export"
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-[12.5px] font-medium transition-colors"
                style={{ border: "1px solid var(--line-2)", color: "var(--mono)" }}
              >
                ↓ Export all my checks (CSV)
              </a>
            </Row>
            {clerkEnabled && (
              <Row label="Delete account">
                <span className="text-[12.5px]" style={{ color: "var(--muted)" }}>
                  Available under{" "}
                  <span style={{ color: "var(--text)" }}>Account → Manage account</span> (Clerk).
                  Deleting your account removes your saved products and preferences.
                </span>
              </Row>
            )}
          </div>
        </Section>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------- pieces --- */
function Section({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-8">
      <h2 className="text-[13px] font-semibold uppercase tracking-[0.18em]" style={{ color: "var(--text)" }}>
        {title}
      </h2>
      <p className="mb-3 mt-0.5 text-[12.5px]" style={{ color: "var(--muted)" }}>
        {subtitle}
      </p>
      {children}
    </section>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0 last:pb-0" style={{ borderColor: "var(--line)" }}>
      <span className="text-[11px] uppercase tracking-widest" style={{ color: "var(--muted)" }}>
        {label}
      </span>
      <div className="text-right">{children}</div>
    </div>
  );
}
