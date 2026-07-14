/**
 * Auth is provided by Clerk. To keep the app runnable *before* Clerk keys are
 * wired in (and so the existing compliance/feasibility features can be developed
 * and verified without an account), everything Clerk-related is gated on the
 * presence of the publishable key.
 *
 *   - keys present  -> full auth: ClerkProvider mounts, middleware protects /app/*,
 *                      the top bar shows the real account menu.
 *   - keys absent   -> "dev mode": provider/middleware become pass-throughs so the
 *                      app still boots. A visible banner makes this obvious.
 *
 * This flag is safe to read on both server and client because it only references
 * the NEXT_PUBLIC_ key (inlined at build time), never the secret.
 */
export const clerkEnabled = Boolean(
  process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY,
);

/** Where users land after signing in / up, and where the app shell lives. */
export const AFTER_AUTH_URL = "/app/dashboard";
export const SIGN_IN_URL = "/sign-in";
export const SIGN_UP_URL = "/sign-up";
