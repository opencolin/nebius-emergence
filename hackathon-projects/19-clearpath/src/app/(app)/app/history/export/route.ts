import type { NextRequest } from "next/server";
import { listChecks } from "@/lib/checks";
import { modeLabel, type CheckSummary } from "@/lib/check-types";

// CSV export of the current user's checks, honoring the same filters as the page.
// Owner-scoped: listChecks forwards the caller's verified session token. Pages
// through the full filtered result set (not just one screen), capped for safety.
export const dynamic = "force-dynamic";

const PAGE = 100;
const MAX_ROWS = 5000; // hard cap so a huge history can't produce an unbounded response

function csvCell(v: unknown): string {
  const s = v == null ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const HEADERS = [
  "id",
  "date",
  "product",
  "hts_code",
  "origin",
  "destination",
  "transport_mode",
  "consignee",
  "verdict",
  "fired_rule",
  "landed_cost",
];

function toRow(c: CheckSummary): string {
  return [
    c.id,
    c.ts ?? "",
    c.product_desc ?? "",
    c.hts_code ?? "",
    c.origin ?? "",
    c.destination ?? "",
    modeLabel(c.transport_mode),
    c.consignee ?? "",
    c.verdict ?? "",
    c.fired_rule ?? "",
    c.landed_cost ?? "",
  ]
    .map(csvCell)
    .join(",");
}

export async function GET(req: NextRequest) {
  const sp = req.nextUrl.searchParams;
  const filters = {
    verdict: sp.get("verdict") ?? undefined,
    search: sp.get("search") ?? undefined,
    country: sp.get("country") ?? undefined,
    mode: sp.get("mode") ?? undefined,
    dateFrom: sp.get("from") ?? undefined,
    dateTo: sp.get("to") ?? undefined,
    sort: sp.get("sort") ?? "date",
    order: sp.get("order") ?? "desc",
  };

  const rows: CheckSummary[] = [];
  let offset = 0;
  for (;;) {
    const { items, filtered_total, ok } = await listChecks({ ...filters, limit: PAGE, offset });
    if (!ok) {
      return new Response("Could not reach the compliance API.", { status: 503 });
    }
    rows.push(...items);
    offset += PAGE;
    if (items.length === 0 || rows.length >= filtered_total || rows.length >= MAX_ROWS) break;
  }

  const csv = [HEADERS.join(","), ...rows.map(toRow)].join("\n");
  return new Response(csv, {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="clearpath-history.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
