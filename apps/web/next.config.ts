import type { NextConfig } from "next";

// Where the API runs. The web app proxies /v1 to it, so the browser talks to one
// origin and the session cookie needs no cross-site setup.
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

// The hosted website is exported as plain files and served from a CDN, which never
// sleeps and needs no server. The host then passes /v1 to the API (see render.yaml).
// Without NEXT_OUTPUT=export this is an ordinary Next.js server, for work on your own
// computer, and it passes /v1 on itself.
const staticExport = process.env.NEXT_OUTPUT === "export";

const nextConfig: NextConfig = {
  env: {
    // Lets the browser ask a sleeping API to wake at its own address (see api-client).
    NEXT_PUBLIC_API_WAKE_URL: `${apiUrl}/health`,
    // Set only for the exported site: the browser then calls the API directly.
    NEXT_PUBLIC_API_URL: staticExport ? apiUrl : "",
  },
  transpilePackages: ["@prepmitra/api-client"],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  ...(staticExport
    ? {
        output: "export" as const,
        // Every page becomes <path>/index.html, which any file host serves at <path>/.
        trailingSlash: true,
      }
    : {
        experimental: {
          // With local file storage, PDF uploads pass through the /v1 proxy below, and
          // Next.js buffers at most 10 MB by default. The API enforces the real limit
          // (MAX_FILE_MB, 50 by default). With Cloudflare R2 uploads go straight to R2.
          proxyClientMaxBodySize: "60mb",
          proxyTimeout: 120_000,
        },
        async rewrites() {
          return [{ source: "/v1/:path*", destination: `${apiUrl}/v1/:path*` }];
        },
      }),
};

export default nextConfig;
