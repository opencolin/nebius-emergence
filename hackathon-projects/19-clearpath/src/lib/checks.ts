/**
 * Server-only data access for per-user compliance checks. Talks to the FastAPI
 * backend, attaching the caller's Clerk session token so the backend can verify the
 * user server-side. NEVER import this from a client component — it would leak the
 * session token into the browser bundle. Client code saves via `@/lib/actions`.
 */
import { auth } from "@clerk/nextjs/server";
import { clerkEnabled } from "./auth";
import type { ChecksResponse, CheckDetail } from "./check-types";

// Server→server: reach the backend directly (a server component has no browser origin
// to hang the "/api" rewrite off). Mirrors next.config's BACKEND_ORIGIN default.
const BACKEND = process.env.BACKEND_ORIGIN ?? "http://127.0.0.1:8000";

/**
 * Auth headers for a backend call. With Clerk on, we forward the verified session
 * JWT; the backend trusts only its `sub`. With Clerk off (dev mode), we fall back to
 * a stable dev user so the app stays runnable without accounts.
 */
export async function backendAuthHeaders(): Promise<Record<string, string>> {
  if (!clerkEnabled) return { "X-Dev-User": "dev-user" };
  try {
    const { getToken } = await auth();
    const token = await getToken();
    if (token) return { Authorization: `Bearer ${token}` };
  } catch {
    /* not signed in / no session — fall through to dev header */
  }
  return { "X-Dev-User": "dev-user" };
}

export { BACKEND };

export type ListChecksOpts = {
  limit?: number;
  offset?: number;
  verdict?: string;
  search?: string;
  country?: string;
  mode?: string;
  dateFrom?: string;
  dateTo?: string;
  sort?: string;
  order?: string;
};

/** List the current user's checks with optional server-side filters + sorting.
 *  Never throws — a backend outage yields an empty, ok:false result so the page
 *  still renders. Filtering/sorting/pagination all happen server-side and stay
 *  owner-scoped (see backend checks_db.list_checks). */
export async function listChecks(opts: ListChecksOpts = {}): Promise<ChecksResponse> {
  const empty: ChecksResponse = {
    ok: false,
    total: 0,
    filtered_total: 0,
    stats: { APPROVE: 0, BLOCK: 0, ESCALATE_TO_HUMAN: 0 },
    items: [],
    facets: { destinations: [], modes: [] },
  };

  const qs = new URLSearchParams();
  qs.set("limit", String(opts.limit ?? 10));
  qs.set("offset", String(opts.offset ?? 0));
  if (opts.verdict) qs.set("verdict", opts.verdict);
  if (opts.search) qs.set("search", opts.search);
  if (opts.country) qs.set("country", opts.country);
  if (opts.mode) qs.set("mode", opts.mode);
  if (opts.dateFrom) qs.set("date_from", opts.dateFrom);
  if (opts.dateTo) qs.set("date_to", opts.dateTo);
  if (opts.sort) qs.set("sort", opts.sort);
  if (opts.order) qs.set("order", opts.order);

  try {
    const res = await fetch(`${BACKEND}/checks?${qs.toString()}`, {
      headers: await backendAuthHeaders(),
      cache: "no-store",
    });
    if (!res.ok) return empty;
    const data = (await res.json()) as Omit<ChecksResponse, "ok">;
    return { ok: true, ...data };
  } catch {
    return empty;
  }
}

/** One check's full detail, owner-scoped. Returns null if missing/forbidden/unreachable. */
export async function getCheck(id: number): Promise<CheckDetail | null> {
  try {
    const res = await fetch(`${BACKEND}/checks/${id}`, {
      headers: await backendAuthHeaders(),
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as CheckDetail;
  } catch {
    return null;
  }
}
