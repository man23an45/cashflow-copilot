import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Local development: send /api/* to the FastAPI server (uvicorn on :8000).
  // On Vercel the Services router sends /api/* to the Python service instead.
  async rewrites() {
    if (process.env.NODE_ENV !== "development") return [];
    const target = process.env.BACKEND_DEV_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${target}/api/:path*` }];
  },
};

export default nextConfig;
