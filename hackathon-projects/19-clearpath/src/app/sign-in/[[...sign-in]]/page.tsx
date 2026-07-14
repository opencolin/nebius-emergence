import Link from "next/link";
import { SignIn } from "@clerk/nextjs";
import { clerkEnabled, AFTER_AUTH_URL } from "@/lib/auth";

export default function SignInPage() {
  return (
    <div className="h-full flex items-center justify-center p-6">
      {clerkEnabled ? (
        <SignIn />
      ) : (
        <DevAuthNotice title="Sign in" />
      )}
    </div>
  );
}

function DevAuthNotice({ title }: { title: string }) {
  return (
    <div
      className="max-w-sm text-center rounded-lg px-8 py-10"
      style={{ background: "var(--panel-2)", border: "1px solid var(--line-2)" }}
    >
      <div className="text-lg font-medium mb-2" style={{ color: "var(--text)" }}>
        {title}
      </div>
      <p className="text-[13px] leading-relaxed mb-5" style={{ color: "var(--muted)" }}>
        Authentication isn&apos;t configured yet. Add your Clerk keys to
        <span className="font-mono"> .env.local</span> to enable {title.toLowerCase()}.
      </p>
      <Link
        href={AFTER_AUTH_URL}
        className="inline-block px-5 py-2.5 rounded-md font-semibold text-[13px]"
        style={{ background: "var(--accent)", color: "var(--on-accent)" }}
      >
        Continue to the app →
      </Link>
    </div>
  );
}
