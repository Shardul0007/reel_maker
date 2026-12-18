import path from "node:path";
import { config } from "dotenv";
import type { NextConfig } from "next";

// All settings come from the repo-root .env (shared with the worker). Server-only: nothing here is NEXT_PUBLIC_.
config({ path: path.resolve(process.cwd(), "..", ".env"), quiet: true });
const nextConfig: NextConfig = {
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
