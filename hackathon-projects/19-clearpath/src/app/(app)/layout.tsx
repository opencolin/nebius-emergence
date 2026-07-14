import { auth } from "@clerk/nextjs/server";
import AppShell from "@/components/app-shell";
import { clerkEnabled } from "@/lib/auth";

/**
 * Shared shell for every authenticated /app/* page. The middleware already
 * guarantees a signed-in user here (when Clerk is enabled); we resolve the
 * user's ID so pages under this layout can scope data per user later.
 */
export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  let userId: string | null = null;
  if (clerkEnabled) {
    ({ userId } = await auth());
  }

  return <AppShell userId={userId}>{children}</AppShell>;
}
