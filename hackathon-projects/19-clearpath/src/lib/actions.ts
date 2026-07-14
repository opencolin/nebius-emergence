"use server";

/**
 * Server actions for compliance-check persistence. The check page is a client
 * component (it streams the live audit feed), so it cannot call the backend with the
 * user's session token directly. Instead it invokes `saveCheck` — which runs on the
 * Next server, where Clerk's `auth()` yields a verified token to forward. This keeps
 * the token server-side and lets the client stay Clerk-hook-free (important for the
 * dev-mode fallback where ClerkProvider isn't mounted).
 */
import { BACKEND, backendAuthHeaders } from "./checks";
import type { SaveResult } from "./check-types";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function saveCheck(pkg: any): Promise<SaveResult> {
  // Only completed runs (with a final verdict) are persistable.
  if (!pkg?.verdict?.verdict) return { error: "no final verdict to save" };
  try {
    const res = await fetch(`${BACKEND}/checks`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(await backendAuthHeaders()) },
      body: JSON.stringify({ package: pkg }),
    });
    if (!res.ok) {
      const detail = await res.text().catch(() => "");
      return { error: `save failed (HTTP ${res.status})${detail ? `: ${detail}` : ""}` };
    }
    return (await res.json()) as { id: number };
  } catch (e) {
    return { error: `save failed: ${String(e)}` };
  }
}
