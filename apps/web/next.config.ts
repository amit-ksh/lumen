import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { NextConfig } from "next";

const { version } = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };

const nextConfig: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: fileURLToPath(new URL("../..", import.meta.url)),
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
        destination: `http://${apiHost()}:${testApiPort()}/health/:probe`,
      },
      {
        source: "/api/v1/:path*",
        destination: `http://${apiHost()}:${testApiPort()}/api/v1/:path*`,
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

// The containerised demo builds with LUMEN_API_HOST=api (the Compose service name). The value is
// baked into the build, restricted to a bare lowercase hostname, and defaults to loopback.
function apiHost(): string {
  const host = process.env.LUMEN_API_HOST;
  return host && /^[a-z][a-z0-9-]{0,62}$/.test(host) ? host : "127.0.0.1";
}
