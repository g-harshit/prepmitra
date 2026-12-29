import type { NextConfig } from "next";

// Where the API runs. The web app proxies /v1 to it, so the browser talks to one
// origin and the session cookie needs no cross-site setup.
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  env: {
    // Lets the browser ask a sleeping API to wake at its own address (see api-client).
    NEXT_PUBLIC_API_WAKE_URL: `${apiUrl}/health`,
  },
  cacheComponents: true,
  partialPrefetching: true,
  transpilePackages: ["@prepmitra/api-client"],
  experimental: {
    // With local file storage, PDF uploads pass through the /v1 proxy below, and
    // Next.js buffers at most 10 MB by default. The API enforces the real limit
    // (MAX_FILE_MB, 50 by default). With Cloudflare R2 uploads go straight to R2.
    proxyClientMaxBodySize: "60mb",
    // A hosted API that has gone to sleep takes about a minute to answer its first
    // request. The default wait of 30 seconds would show an error instead.
    proxyTimeout: 120_000,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/v1/:path*", destination: `${apiUrl}/v1/:path*` }];
  },
};

export default nextConfig;
