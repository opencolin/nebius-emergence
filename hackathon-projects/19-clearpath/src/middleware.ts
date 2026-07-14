import { NextResponse, type NextRequest } from "next/server";
import { clerkMiddleware, createRouteMatcher } from "@clerk/nextjs/server";
import { clerkEnabled } from "@/lib/auth";

// Everything under /app/* is authenticated. Public: landing (/), sign-in, sign-up,
// and the /api/* proxy to the FastAPI backend.
const isProtectedRoute = createRouteMatcher(["/app(.*)"]);

// When Clerk keys are absent we cannot run clerkMiddleware (it needs a secret key),
// so we fall back to a no-op pass-through and the app stays usable in "dev mode".
const passthrough = (_req: NextRequest) => NextResponse.next();

export default clerkEnabled
  ? clerkMiddleware(async (auth, req) => {
      if (isProtectedRoute(req)) await auth.protect();
    })
  : passthrough;

export const config = {
  matcher: [
    // Skip Next internals and static files, unless found in search params.
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    // Always run for API routes.
    "/(api|trpc)(.*)",
    // Clerk auto-proxy path (keyless / handshake) — must run through middleware.
    "/__clerk/:path*",
  ],
};
