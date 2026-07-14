"use client";

import { useClerk, useUser } from "@clerk/nextjs";

/**
 * Account section. Profile display + editing are Clerk's job — we show a compact
 * card and defer to Clerk's <UserProfile /> (opened as a modal) for editing
 * name/email/password/connected accounts. Plus a clear sign-out.
 */
export default function AccountSection() {
  const { user, isLoaded } = useUser();
  const { openUserProfile, signOut } = useClerk();

  if (!isLoaded) {
    return <div className="text-[13px]" style={{ color: "var(--muted)" }}>Loading account…</div>;
  }
  if (!user) {
    return <div className="text-[13px]" style={{ color: "var(--muted)" }}>Not signed in.</div>;
  }

  const email = user.primaryEmailAddress?.emailAddress ?? "—";
  const name = user.fullName || user.username || email.split("@")[0];

  return (
    <div
      className="flex flex-wrap items-center gap-4 rounded-xl px-5 py-4"
      style={{ border: "1px solid var(--line-2)", background: "var(--panel)" }}
    >
      {user.imageUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={user.imageUrl}
          alt=""
          width={56}
          height={56}
          className="rounded-full"
          style={{ border: "1px solid var(--line-2)" }}
        />
      ) : (
        <div
          className="flex h-14 w-14 items-center justify-center rounded-full text-[20px] font-bold"
          style={{ background: "var(--panel-2)", color: "var(--accent)", border: "1px solid var(--line-2)" }}
        >
          {name.charAt(0).toUpperCase()}
        </div>
      )}

      <div className="min-w-0 flex-1">
        <div className="truncate text-[16px] font-semibold" style={{ color: "var(--text)" }}>
          {name}
        </div>
        <div className="truncate text-[13px]" style={{ color: "var(--muted)" }}>
          {email}
        </div>
      </div>

      <div className="flex items-center gap-2.5">
        <button
          onClick={() => openUserProfile()}
          className="rounded-lg px-4 py-2 text-[13px] font-semibold transition-transform hover:scale-[1.02]"
          style={{ background: "var(--accent)", color: "var(--on-accent)" }}
        >
          Manage account
        </button>
        <button
          onClick={() => signOut({ redirectUrl: "/" })}
          className="rounded-lg px-4 py-2 text-[13px] font-medium transition-colors"
          style={{ border: "1px solid var(--line-2)", color: "var(--danger)" }}
        >
          Sign out
        </button>
      </div>
    </div>
  );
}
