import path from "node:path";
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  agentRules: false,
  allowedDevOrigins: ["127.0.0.1"],
  poweredByHeader: false,
  // Obraz kontenera: samodzielny serwer (bez node_modules w obrazie); korzeń śledzenia plików
  // to korzeń monorepo, bo @goatcash/contracts leży poza apps/web.
  output: "standalone",
  outputFileTracingRoot: path.join(import.meta.dirname, "../.."),
  transpilePackages: ["@goatcash/contracts"],
};

export default nextConfig;
