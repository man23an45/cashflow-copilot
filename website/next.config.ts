import type { NextConfig } from "next";

// The live demo on the landing page talks to the real app's API through this
// site (/demo-api/* → the app's /api/*), so the browser never needs CORS and the
// demo always runs the same tested code as the product. The demo asks for free
// mode only, so a visitor can never spend paid AI credits.
const APP_URL = (process.env.NEXT_PUBLIC_APP_URL ?? "").replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    if (!APP_URL) return [];
    return [{ source: "/demo-api/:path*", destination: `${APP_URL}/api/:path*` }];
  },
};

export default nextConfig;
