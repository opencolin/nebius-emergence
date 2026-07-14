"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton } from "@clerk/nextjs";
import { clerkEnabled } from "@/lib/auth";
import Logo from "@/components/logo";

/* Sidebar nav — matches the mission-control aesthetic: near-black, green accent, mono. */
const NAV: { href: string; label: string; icon: string }[] = [
  { href: "/app/dashboard", label: "Dashboard", icon: "◧" },
  { href: "/app/check", label: "New Check", icon: "✚" },
  { href: "/app/feasibility", label: "Feasibility", icon: "▦" },
  { href: "/app/history", label: "History", icon: "≡" },
  { href: "/app/settings", label: "Settings", icon: "⚙" },
];

/* Per-route page title shown in the (single, merged) top bar. Kept separate from the
   sidebar labels so the header can read "Compliance Check" while the nav CTA is "New Check". */
const TITLES: { href: string; title: string }[] = [
  { href: "/app/dashboard", title: "Dashboard" },
  { href: "/app/check", title: "Compliance Check" },
  { href: "/app/feasibility", title: "Feasibility Matrix" },
  { href: "/app/history", title: "History" },
  { href: "/app/settings", title: "Settings" },
];

export default function AppShell({
  children,
  userId,
}: {
  children: React.ReactNode;
  userId: string | null;
}) {
  const path = usePathname();
  const title =
    TITLES.find((t) => path === t.href || path.startsWith(t.href + "/"))?.title ??
    "ClearPath";

  return (
    <div className="h-full flex" style={{ background: "var(--bg)" }}>
      {/* ---------------- sidebar ---------------- */}
      <aside
        className="flex flex-col shrink-0 border-r"
        style={{ width: 220, borderColor: "var(--line)", background: "var(--bg-2)" }}
      >
        {/* brand — Corridor mark + wordmark (see components/logo.tsx) */}
        <Link
          href="/app/dashboard"
          className="flex items-center px-4 h-14 border-b shrink-0"
          style={{ borderColor: "var(--line)", color: "var(--text)" }}
        >
          <Logo size={22} wordmarkSize={16} gap={9} />
        </Link>

        {/* nav */}
        <nav className="flex-1 overflow-y-auto py-3 flex flex-col gap-1 px-2">
          {NAV.map((l) => {
            const active = path === l.href || path.startsWith(l.href + "/");
            return (
              <Link
                key={l.href}
                href={l.href}
                className="flex items-center gap-3 px-3 py-2 rounded-md text-[13px] tracking-wide transition-colors"
                style={{
                  color: active ? "var(--accent)" : "var(--muted)",
                  background: active ? "rgba(89, 128, 166,0.08)" : "transparent",
                  border: `1px solid ${active ? "rgba(89, 128, 166,0.35)" : "transparent"}`,
                }}
              >
                <span className="text-[13px] w-4 text-center" style={{ opacity: 0.9 }}>
                  {l.icon}
                </span>
                {l.label}
              </Link>
            );
          })}
        </nav>

        {/* footer tag */}
        <div
          className="px-4 py-3 border-t text-[10px] font-mono"
          style={{ borderColor: "var(--line)", color: "var(--muted)" }}
        >
          verified · deterministic gate
        </div>
      </aside>

      {/* ---------------- main column ---------------- */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* top bar — single merged header: page title + tagline (left),
            pipeline descriptor + account menu (right). The CLEARPATH brand lives
            once in the sidebar, so it is deliberately not repeated here. */}
        <header
          className="flex items-center justify-between gap-4 px-5 h-14 border-b shrink-0"
          style={{ borderColor: "var(--line)", background: "var(--bg-2)" }}
        >
          <div className="flex items-baseline gap-3 min-w-0">
            <span
              className="font-semibold tracking-[0.14em] text-sm truncate"
              style={{ color: "var(--accent)" }}
            >
              {title}
            </span>
            <span
              className="text-[11px] uppercase tracking-widest hidden sm:inline shrink-0"
              style={{ color: "var(--muted)" }}
            >
              verified trade compliance
            </span>
          </div>

          <div className="flex items-center gap-4 shrink-0">
            <span
              className="text-[11px] font-mono hidden lg:inline"
              style={{ color: "var(--muted)" }}
            >
              planner · classifier · verifier → deterministic gate
            </span>
            {clerkEnabled ? (
              <UserButton appearance={{ elements: { avatarBox: "w-8 h-8" } }} />
            ) : (
              <span
                className="text-[10px] font-mono px-2 py-1 rounded"
                style={{ color: "var(--warn)", border: "1px solid var(--warn)" }}
                title="Add Clerk keys to .env.local to enable accounts"
              >
                dev mode · no auth
              </span>
            )}
          </div>
        </header>

        {/* page — data-user-id lets pages scope data per user later */}
        <main className="flex-1 min-h-0" data-user-id={userId ?? ""}>
          {children}
        </main>
      </div>
    </div>
  );
}
