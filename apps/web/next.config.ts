import { readFileSync } from "node:fs";
import type { NextConfig } from "next";

const { version } = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  devIndicators: false,
  env: {
    NEXT_PUBLIC_LUMEN_VERSION: version,
    NEXT_PUBLIC_LUMEN_BUILD: process.env.NEXT_PUBLIC_LUMEN_BUILD ?? "",
  },
  distDir:
    process.env.LUMEN_E2E === "true"
      ? ".next/e2e"
      : /^\.next-[a-z0-9]{1,16}$/.test(process.env.LUMEN_DIST_DIR ?? "")
        ? process.env.LUMEN_DIST_DIR
        : ".next",
  async rewrites() {
    return [
      {
        source: "/health/:probe(live|ready)",
        destination: `http://127.0.0.1:${testApiPort()}/health/:probe`,
      },
      {
        source: "/api/v1/:path*",
        destination: `http://127.0.0.1:${testApiPort()}/api/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;

function testApiPort(): string {
  if (process.env.LUMEN_E2E !== "true") {
    const port = process.env.LUMEN_API_PORT;
    return port && /^\d{4,5}$/.test(port) ? port : "8000";
  }
  if (process.env.NODE_ENV === "production")
    throw new Error("Test API configuration is forbidden in production");
  const value = process.env.LUMEN_E2E_API_PORT;
  if (
    !value ||
    !/^\d{4,5}$/.test(value) ||
    Number(value) < 1024 ||
    Number(value) > 65535
  )
    throw new Error("A loopback test API port is required");
  return value;
}
