"use server";

/**
 * Server actions that mutate/read the current user's app settings in Clerk
 * publicMetadata. Client components (the settings forms, the intake pre-fill) call
 * these — the Clerk secret stays server-side, and every write is scoped to the
 * verified `userId` from the session (never a client-claimed id).
 */
import { auth, clerkClient, currentUser } from "@clerk/nextjs/server";
import { clerkEnabled } from "./auth";
import {
  EMPTY_SETTINGS,
  parseSettings,
  type Preferences,
  type SavedProduct,
  type UserSettings,
} from "./user-settings";

type ActionResult = { ok: boolean; error?: string };

async function readSettings(): Promise<UserSettings> {
  if (!clerkEnabled) return EMPTY_SETTINGS;
  try {
    const user = await currentUser();
    return parseSettings(user?.publicMetadata);
  } catch {
    return EMPTY_SETTINGS;
  }
}

async function writeSettings(next: UserSettings): Promise<void> {
  const { userId } = await auth();
  if (!userId) throw new Error("not signed in");
  const client = await clerkClient();
  await client.users.updateUserMetadata(userId, {
    publicMetadata: { preferences: next.preferences, savedProducts: next.savedProducts },
  });
}

/** Read action so client components can fetch settings without a Clerk provider hook. */
export async function getSettingsAction(): Promise<UserSettings> {
  return readSettings();
}

export async function savePreferences(prefs: Preferences): Promise<ActionResult> {
  if (!clerkEnabled) return { ok: false, error: "accounts are disabled in dev mode" };
  try {
    const cur = await readSettings();
    await writeSettings({
      ...cur,
      preferences: {
        defaultOrigin: (prefs.defaultOrigin ?? "").trim(),
        defaultMode: (prefs.defaultMode ?? "").trim(),
        defaultDestinations: (prefs.defaultDestinations ?? []).filter(Boolean).slice(0, 10),
      },
    });
    return { ok: true };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

export async function saveProduct(
  name: string,
  profile: Record<string, unknown>,
): Promise<ActionResult & { id?: string }> {
  if (!clerkEnabled) return { ok: false, error: "accounts are disabled in dev mode" };
  try {
    const cur = await readSettings();
    const id = `sp_${Date.now().toString(36)}${Math.floor(Math.random() * 1e6).toString(36)}`;
    const product: SavedProduct = { id, name: name.trim() || "Saved product", profile };
    // newest first, replacing any existing save with the same name; cap so
    // publicMetadata stays well under Clerk's size limit
    const savedProducts = [
      product,
      ...cur.savedProducts.filter((p) => p.name.toLowerCase() !== product.name.toLowerCase()),
    ].slice(0, 30);
    await writeSettings({ ...cur, savedProducts });
    return { ok: true, id };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

export async function deleteProduct(id: string): Promise<ActionResult> {
  if (!clerkEnabled) return { ok: false, error: "accounts are disabled in dev mode" };
  try {
    const cur = await readSettings();
    await writeSettings({ ...cur, savedProducts: cur.savedProducts.filter((p) => p.id !== id) });
    return { ok: true };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}
