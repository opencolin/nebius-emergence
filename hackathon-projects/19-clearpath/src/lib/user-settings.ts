/**
 * Per-user app settings — preferences + saved products — stored in the signed-in
 * user's Clerk `publicMetadata`. This keeps them owner-scoped by construction (they
 * live on the Clerk user, deleted with the account) with no extra DB table, and lets
 * the client read them via a server action.
 *
 * This module is pure/shared: types + a parser + a server read. Mutations live in
 * `settings-actions.ts` (they need the Clerk backend client).
 */
import { currentUser } from "@clerk/nextjs/server";
import { clerkEnabled } from "./auth";

export type Preferences = {
  defaultOrigin: string;
  defaultMode: string;
  defaultDestinations: string[];
};

export type SavedProduct = {
  id: string;
  name: string;
  // A ProductProfile-shaped object (same shape the intake builds) so it can pre-fill
  // a new check. Kept loose here — the intake owns the exact field contract.
  profile: Record<string, unknown>;
};

export type UserSettings = {
  preferences: Preferences;
  savedProducts: SavedProduct[];
};

export const EMPTY_SETTINGS: UserSettings = {
  preferences: { defaultOrigin: "", defaultMode: "", defaultDestinations: [] },
  savedProducts: [],
};

/** Coerce whatever is in publicMetadata into a well-formed UserSettings. */
export function parseSettings(meta: unknown): UserSettings {
  const m = (meta ?? {}) as Record<string, unknown>;
  const p = (m.preferences ?? {}) as Record<string, unknown>;
  const dest = p.defaultDestinations;
  const products = m.savedProducts;
  return {
    preferences: {
      defaultOrigin: typeof p.defaultOrigin === "string" ? p.defaultOrigin : "",
      defaultMode: typeof p.defaultMode === "string" ? p.defaultMode : "",
      defaultDestinations: Array.isArray(dest) ? dest.filter((x): x is string => typeof x === "string") : [],
    },
    savedProducts: Array.isArray(products)
      ? products.filter(
          (sp): sp is SavedProduct =>
            !!sp && typeof (sp as SavedProduct).id === "string" && typeof (sp as SavedProduct).name === "string",
        )
      : [],
  };
}

/** Read the current user's settings, server-side. Never throws. */
export async function getUserSettings(): Promise<UserSettings> {
  if (!clerkEnabled) return EMPTY_SETTINGS;
  try {
    const user = await currentUser();
    return parseSettings(user?.publicMetadata);
  } catch {
    return EMPTY_SETTINGS;
  }
}
