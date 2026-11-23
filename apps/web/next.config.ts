import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  devIndicators: false,
  distDir: process.env.MEDIGUARD_E2E === "true" ? ".next/e2e" : ".next",
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `http://127.0.0.1:${testApiPort()}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;

function testApiPort(): string {
  if (process.env.MEDIGUARD_E2E !== "true") {
    const port = process.env.MEDIGUARD_API_PORT;
    return port && /^\d{4,5}$/.test(port) ? port : "8000";
  }
  if (process.env.NODE_ENV === "production")
    throw new Error("Test API configuration is forbidden in production");
  const value = process.env.MEDIGUARD_E2E_API_PORT;
  if (
    !value ||
    !/^\d{4,5}$/.test(value) ||
    Number(value) < 1024 ||
    Number(value) > 65535
  )
    throw new Error("A loopback test API port is required");
  return value;
}
