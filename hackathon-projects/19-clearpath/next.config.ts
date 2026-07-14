import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Do NOT gzip responses. Next otherwise compresses the proxied SSE stream, which
  // buffers it and breaks the browser's incremental parsing of the live audit feed.
  compress: false,
  // Allow the dev server to be reached via tunnel origins (Next 16 blocks non-localhost
  // dev origins otherwise). Cisco Umbrella MITMs *.ngrok-free.app, so we also serve via
  // a Cloudflare quick tunnel (*.trycloudflare.com), which it does not intercept.
  allowedDevOrigins: ["rested-decent-sunfish.ngrok-free.app", "*.trycloudflare.com"],
  // Proxy API calls through the Next server so the whole demo works behind a single
  // origin (e.g. one ngrok tunnel). Browser hits same-origin /api/*, Next forwards to
  // the local FastAPI backend. SSE streams pass through.
  async rewrites() {
    const backend = process.env.BACKEND_ORIGIN ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
};

export default nextConfig;
